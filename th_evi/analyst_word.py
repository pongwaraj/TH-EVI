"""Editable A4 Analyst reports. Layout follows the TCE Mae Rim brief."""
from io import BytesIO
from math import cos, log, pi, radians, tan
from typing import Literal

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from fastapi import APIRouter, Depends, HTTPException, Response
from PIL import Image, ImageDraw

from . import analyst_auth, analyst_data, area_engine, spatial
from .area_pdf import HERE, Pin
from .owner_pdf import OwnerReport
from .owner_proposal import HeatmapSnapshot
from .heatmap import generate_province_heatmap

router = APIRouter()

NAVY, TEAL, GREY = "14324B", "00706B", "455E70"
CASES = ("Low", "Base", "Best")


class WordPin(Pin):
    location_only: bool = False


def element(name, **attrs):
    node = OxmlElement("w:" + name)
    for k, v in attrs.items():
        node.set(qn("w:" + k), str(v))
    return node


def text(p, value, size=16, color=NAVY, bold=False):
    run = p.add_run(str(value))
    font = run.font
    font.name = "TH Sarabun New"
    font.size = Pt(size)
    font.bold = font.cs_bold = bold
    font.color.rgb = RGBColor.from_string(color)
    props = run._r.get_or_add_rPr()
    props.rFonts.set(qn("w:cs"), font.name)
    props.append(element("szCs", val=int(size * 2)))
    return run


def line(doc, value, size=16, color=NAVY, bold=False, before=3, p=None):
    p = p if p is not None else doc.add_paragraph()
    fmt = p.paragraph_format
    fmt.space_before, fmt.space_after = Pt(before), Pt(0)
    fmt.line_spacing = Pt(size + 3)
    text(p, value, size, color, bold)
    return p


def heading(doc, label):
    p = line(doc, label, 19, TEAL, True, 7)
    p.paragraph_format.keep_with_next = True


def frame(report, owner):
    doc = Document()
    s = doc.sections[0]
    s.page_width, s.page_height = Cm(21), Cm(29.7)
    s.left_margin = s.right_margin = s.bottom_margin = Cm(1.9)
    s.top_margin, s.header_distance, s.footer_distance = Cm(2.45), Cm(.6), Cm(.85)
    p = s.header.paragraphs[0]
    p.style = doc.styles["Normal"]
    p.paragraph_format.tab_stops.add_tab_stop(Cm(17.1), WD_TAB_ALIGNMENT.RIGHT)
    p.add_run().add_picture(str(HERE / "static/tce-logo.png"), width=Cm(2.25))
    label = "SITE PROPOSAL" if owner else "AREA ANALYSIS"
    text(p, f"\t{label}     /     {report.region}", 13, GREY, True)
    p = s.footer.paragraphs[0]
    p.style = doc.styles["Normal"]
    p.paragraph_format.tab_stops.add_tab_stop(Cm(17.1), WD_TAB_ALIGNMENT.RIGHT)
    audience = "ข้อเสนอสำหรับเจ้าของพื้นที่" if owner else "เอกสารสำหรับผู้บริหาร"
    text(p, f"TCE PROJECT     •     {audience}\t", 13, GREY, True)
    p._p.append(element("fldSimple", instr="PAGE"))
    doc.core_properties.title = f"{label} · {report.name}"
    doc.core_properties.author = "TCE Project"
    line(doc, report.name, 25, NAVY, True, 0)
    line(doc, f"{report.region}     •     พิกัด {report.coords}     •     ปีวิเคราะห์ {report.pin.year + 543}", 14, GREY)
    return doc


def table(doc, rows, widths):
    t = doc.add_table(rows=len(rows), cols=len(widths))
    t.autofit = False
    for col, width in zip(t.columns, widths):
        col.width = Cm(width)
    for i, row in enumerate(rows):
        for j, value in enumerate(row):
            cell = t.cell(i, j)
            cell.width = Cm(widths[j])
            fill = NAVY if not i else "D6EEEB" if i == 2 else "ECF4FA"
            cell._tc.get_or_add_tcPr().append(element("shd", fill=fill))
            p = line(doc, value, 15, "FFFFFF" if not i else NAVY, i in (0, 2), 2, cell.paragraphs[0])
            p.alignment = WD_ALIGN_PARAGRAPH.RIGHT if i and j else WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_after = Pt(2)


def location_image(r):
    pin = r.pin
    source = HeatmapSnapshot(png_base64=pin.competition_map, layer="demand",
                             resolution_km=1, year=pin.year).image_stream()
    with Image.open(source) as im:
        side = im.width
        if side != im.height or abs(side - 11600 / (40075016.686 * cos(radians(pin.lat)) / 2**21)) > 2:
            raise ValueError("Invalid Leaflet map size")
        img = im.convert("RGB")
    draw = ImageDraw.Draw(img)
    mid = side / 2
    def y(lat):
        return log(tan(pi / 4 + radians(lat) / 2))
    def dot(x, y, radius, color):
        draw.ellipse((x-radius, y-radius, x+radius, y+radius), fill=color, outline="white", width=3)
    for _, row in r.rivals:
        x = mid + (float(row["lon"]) - pin.lon) * 2**21 / 360
        dy = (y(pin.lat) - y(float(row["lat"]))) * 2**21 / (2*pi)
        dot(x, mid + dy, 9, "#14324B")
    dot(mid, mid, 13, "#E44E1C")
    stream = BytesIO()
    img.save(stream, "PNG")
    stream.seek(0)
    return stream


def picture(p, stream, width, height):
    with Image.open(stream) as img:
        width = min(width, height * img.width / img.height)
    stream.seek(0)
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(0)
    p.add_run().add_picture(stream, width=Cm(width))


def maps(doc, r):
    pin = r.pin
    heading(doc, "ตำแหน่งโครงการและสถานีชาร์จใกล้เคียง")
    # Paired 82 mm frames keep map scale and marker size comparable on A4.
    base = location_image(r)
    caption = "หมุดส้มคือทำเล" + (" • จุดน้ำเงินคือคู่แข่ง DC" if r.rivals else "")
    if pin.location_only:
        picture(doc.add_paragraph(), base, 8.2, 8.2)
        line(doc, caption, 14, GREY, True, 0).alignment = WD_ALIGN_PARAGRAPH.CENTER
        line(doc, "ยังไม่มีข้อมูล Heat Map ที่หมุดนี้ จึงแสดงเฉพาะแผนที่ทำเล   •   © OpenStreetMap contributors", 14, GREY)
        return
    layer = "ความต้องการ" if pin.heatmap.layer == "demand" else "โอกาสสุทธิ"
    t = doc.add_table(rows=2, cols=2)
    t.autofit = False
    for j, (stream, label) in enumerate([
        (base, caption),
        (pin.heatmap.image_stream(), f"TH-EVI • {layer} • กริด {pin.heatmap.resolution_km:g} กม."),
    ]):
        t.columns[j].width = Cm(8.6)
        cell = t.cell(0, j)
        cell.vertical_alignment = 1
        picture(cell.paragraphs[0], stream, 8.2, 8.2)
        line(t.cell(1, j), label, 13, GREY, True, 1).alignment = WD_ALIGN_PARAGRAPH.CENTER
    line(doc, "หมุดฟ้าคือทำเลที่เลือก สีอ่อนถึงม่วงแสดงระดับจากต่ำไปสูงในแผนที่เดียวกัน   •   © OpenStreetMap contributors", 13, GREY)


def brief(doc, r):
    plan, pin = r.proposal, r.pin
    line(doc, plan.description, 17, NAVY, True)
    maps(doc, r)
    heading(doc, "ประมาณการใช้บริการสถานี")
    if plan.demand is not None:
        rows = [("กรณี", "ครั้งชาร์จ/วัน", "kWh/วัน", "ครั้งชาร์จ/เดือน")]
        for label, (_, row) in zip(CASES, plan.rows):
            rows.append((label, f"{row['sessions']:,.2f}", f"{row['energy']/365:,.1f}", f"{row['sessions']*365/12:,.0f}"))
        table(doc, rows, (3, 4.3, 4.5, 5.4))
        line(doc, plan.basis, 14, GREY)
    else:
        line(doc, "ยังไม่มีจำนวนครั้งชาร์จฐานสำหรับจุดนี้ ควรสำรวจปริมาณรถและเวลาจอดก่อนประเมินยอดชาร์จ")
    heading(doc, "การแข่งขันและข้อเสนอสำหรับผู้บริหาร")
    names = " • ".join(f"{row['name'][:28]} ({km:.2f} กม.)" for km, row in r.rivals[:3])
    if r.rivals:
        line(doc, f"พบคู่แข่ง DC ในรัศมี 5 กม. จำนวน {len(r.rivals)} แห่ง   {names}")
    else:
        line(doc, "TH-EVI ยังไม่มีข้อมูลพิกัดคู่แข่ง DC ในรัศมี 5 กม. ควรตรวจสอบสถานีในพื้นที่เพิ่มเติม")
    nearby = " • ".join(f"{row['name'][:32]} ({km:.2f} กม.)" for km, row in r.pois[:2])
    if nearby:
        line(doc, "จุดสนใจใกล้เคียง   " + nearby)
    line(doc, plan.reason, 15)
    line(doc, "ตรวจทางเข้าออก จำนวนช่องจอดช่วงเร่งด่วน และกำลังไฟก่อนสรุปขนาดสถานี", 15, GREY)


def proposal(doc, r):
    pin, plan = r.pin, r.proposal
    line(doc, "ข้อเสนอโครงการสถานีชาร์จรถยนต์ไฟฟ้า", 21, TEAL, True)
    line(doc, "จัดสรรช่องจอดให้ลูกค้าชาร์จรถระหว่างใช้บริการในพื้นที่โครงการ")
    maps(doc, r)
    heading(doc, "รูปแบบสถานีที่เสนอให้สำรวจ")
    line(doc, plan.description, 17, NAVY, True)
    picture(doc.add_paragraph(), r.art(), 15.5, 6.1)
    line(doc, "ภาพจำลองประกอบการหารือ ตำแหน่งติดตั้งจริงขึ้นอยู่กับผลสำรวจพื้นที่และระบบไฟฟ้า", 14, GREY)
    p = line(doc, "รายรับของเจ้าของพื้นที่", 25, NAVY, True, 0)
    p.paragraph_format.page_break_before = True
    line(doc, r.name, 18, GREY)
    heading(doc, "เงื่อนไขที่ใช้ในข้อเสนอ")
    line(doc, f"{plan.terms}   •   {plan.bays} ช่องจอด", 18, NAVY, True)
    line(doc, "เปรียบเทียบสองทางเลือก โดยเลือกใช้เพียงรูปแบบเดียวตามข้อตกลง")
    heading(doc, "ทางเลือกที่ 1   ค่าเช่าคงที่")
    line(doc, f"{pin.rent:,.2f} บาทต่อช่องต่อเดือน × {plan.bays} ช่อง เท่ากับ {plan.rent:,.2f} บาทต่อเดือน หรือ {plan.rent*12:,.2f} บาทต่อปี")
    heading(doc, "ทางเลือกที่ 2   ส่วนแบ่งตามพลังงานที่ชาร์จ (GP)")
    line(doc, f"เจ้าของพื้นที่ได้รับ {plan.rate:,.4f} บาทต่อ kWh คำนวณจากยอดพลังงานที่จ่ายให้รถในแต่ละรอบเดือน")
    if plan.demand is not None:
        heading(doc, "เปรียบเทียบรายรับต่อเดือน")
        rows = [("กรณี", "พลังงาน (kWh)", "ค่าเช่า (บาท)", "GP (บาท)")]
        for label, (_, row) in zip(CASES, plan.rows):
            units = row["energy"]/12
            rows.append((label, f"{units:,.2f}", f"{plan.rent:,.2f}", f"{units*plan.rate:,.2f}"))
        table(doc, rows, (3, 5, 4.6, 4.6))
        line(doc, plan.basis, 14, GREY)
    else:
        line(doc, "รายรับแบบส่วนแบ่งขึ้นอยู่กับยอดชาร์จจริง จึงยังไม่แสดงยอดรายเดือนจนกว่าจะมีข้อมูลการใช้บริการ")
    if plan.rate > 0 and plan.rent > 0:
        line(doc, f"รายรับทั้งสองแบบเท่ากันเมื่อจ่ายพลังงานประมาณ {plan.rent/plan.rate:,.0f} kWh ต่อเดือน")
    heading(doc, "ขั้นตอนร่วมกับเจ้าของพื้นที่")
    for i, value in enumerate(("กำหนดช่องจอดและเวลาที่ลูกค้าสามารถเข้าใช้บริการ", "สำรวจแนวสายไฟ จุดเชื่อมต่อ และตำแหน่งอุปกรณ์ร่วมกับทีม TCE", "สรุปเงื่อนไขการใช้พื้นที่ รอบชำระเงิน และวิธีตรวจสอบยอดก่อนทำสัญญา"), 1):
        line(doc, f"{i}.  {value}")


def build(pin, owner):
    if (not pin.competition_map or pin.province not in dict(spatial.THAILAND_PROVINCE_PAIRS).values()
            or not (5 <= pin.lat <= 21 and 97 <= pin.lon <= 106)):
        raise ValueError("Invalid location")
    if pin.location_only:
        if pin.heatmap:
            raise ValueError("Unexpected heatmap")
    else:
        if not pin.heatmap or pin.year != pin.heatmap.year:
            raise ValueError("Map mismatch")
        grid = float(pin.heatmap.resolution_km)
        if grid not in (0.25, 0.5, 1, 2):
            raise ValueError("Invalid grid")
        # Match the Analyst map endpoint. Legacy provinces don't use fixed support cells.
        if area_engine.use_pilot(pin.province, "auto"):
            cell = area_engine.analyze_area_cell(pin.lat, pin.lon, pin.province, pin.year, pin.scenario, pin.mode, grid)
            covered = cell["eligibility_status"] != "outside_support"
        else:
            surface = generate_province_heatmap(pin.province, pin.year, pin.scenario, grid, pin.mode, method="auto")
            covered = any(abs(p["lat"] - pin.lat) <= surface["lat_step_deg"] / 2 and
                          abs(p["lon"] - pin.lon) <= surface["lon_step_deg"] / 2 for p in surface["points"])
        if not covered:
            pin = pin.model_copy(update={"location_only": True, "heatmap": None})
    report = OwnerReport(pin)
    doc = frame(report, owner)
    (proposal if owner else brief)(doc, report)
    out = BytesIO()
    doc.save(out)
    return out.getvalue()


@router.post("/api/analyst/{kind}.docx")
def download_word(kind: Literal["area", "proposal"], pin: WordPin, user=Depends(analyst_auth.reports)):
    try:
        content = build(pin, kind == "proposal")
    except ValueError as exc:
        raise HTTPException(422, "ข้อมูลแผนที่ไม่เพียงพอสำหรับทำเลนี้") from exc
    analyst_data.record(user, pin, "word" if kind == "area" else "proposal")
    return Response(content, media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    headers={"Cache-Control": "no-store", "Content-Disposition":
                             f'attachment; filename="TH-EVI-{kind}-{pin.lat:.5f}-{pin.lon:.5f}.docx"'})
