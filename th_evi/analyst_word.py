"""Editable A4 Analyst reports. Layout follows the TCE Mae Rim brief."""
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from base64 import b64encode
from hashlib import sha256
import json
from time import perf_counter
from zipfile import ZipFile, ZIP_STORED
from fastapi import Body
from pydantic import ValidationError
from math import cos, floor, log, pi, radians, tan
from typing import Literal

from decimal import ROUND_HALF_UP
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from fastapi import APIRouter, Depends, HTTPException, Response
from PIL import Image, ImageDraw, ImageFont

from .analyst_context import PROFILES
from .area_pdf import traffic

from . import analyst_auth, analyst_data, area_engine, spatial
from .area_pdf import HERE, Pin
from .owner_pdf import OwnerReport
from .owner_proposal import HeatmapSnapshot
from .heatmap import generate_province_heatmap

router = APIRouter()
# Bound background reads across requests, not per caller. Each loader owns its DB session.
_reference_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="word-reference")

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


TCE_BLUE = "11177B"


def heading(doc, label):
    p = line(doc, label, 19, TCE_BLUE if doc.core_properties.subject == "Area Analysis" else TEAL, True, 7)
    p.paragraph_format.keep_with_next = True


def frame(report, owner, investor=False):
    doc = Document()
    s = doc.sections[0]
    s.page_width, s.page_height = Cm(21), Cm(29.7)
    s.left_margin = s.right_margin = s.bottom_margin = Cm(1.9)
    s.top_margin, s.header_distance, s.footer_distance = Cm(2.45), Cm(.6), Cm(.85)
    p = s.header.paragraphs[0]
    p.style = doc.styles["Normal"]
    p.paragraph_format.tab_stops.add_tab_stop(Cm(17.1), WD_TAB_ALIGNMENT.RIGHT)
    p.add_run().add_picture(str(HERE / "static/tce-logo.png"), width=Cm(2.25))
    label = "INVESTMENT PROPOSAL" if investor else "SITE PROPOSAL" if owner else "AREA ANALYSIS"
    if not owner and not investor:
        doc.core_properties.subject = "Area Analysis"
        text(p, "   TCE PROJECT", 17, TCE_BLUE, True)
        text(p, "\tวิเคราะห์พื้นที่สถานีชาร์จ     /     AREA ANALYSIS", 14, TCE_BLUE, True)
        border = element("pBdr")
        border.append(element("bottom", val="single", sz=10, space=3, color="F45213"))
        p._p.get_or_add_pPr().insert_element_before(border, "w:tabs")
    else:
        text(p, f"\t{label}     /     {report.region}", 13, GREY, True)
    p = s.footer.paragraphs[0]
    p.style = doc.styles["Normal"]
    p.paragraph_format.tab_stops.add_tab_stop(Cm(17.1), WD_TAB_ALIGNMENT.RIGHT)
    audience = "ข้อเสนอการลงทุนสถานีชาร์จ" if investor else "ข้อเสนอสำหรับเจ้าของพื้นที่" if owner else "เอกสารสำหรับผู้บริหาร"
    text(p, f"TCE PROJECT     •     {audience}\t", 13, GREY, True)
    p._p.append(element("fldSimple", instr="PAGE"))
    doc.core_properties.title = f"{label} · {report.name}"
    doc.core_properties.author = "TCE Project"
    line(doc, report.name, 25 if len(report.name)<43 else 20, NAVY, True, 0)
    line(doc, f"{report.region}     •     พิกัด {report.coords}     •     ปีวิเคราะห์ {report.pin.year + 543}", 14, GREY)
    return doc


def table(doc, rows, widths, *, highlight=True, finance=False):
    t = doc.add_table(rows=len(rows), cols=len(widths))
    t.autofit = False
    for col, width in zip(t.columns, widths):
        col.width = Cm(width)
    area = doc.core_properties.subject == "Area Analysis"
    for i, row in enumerate(rows):
        props = t.rows[i]._tr.get_or_add_trPr()
        props.append(element("cantSplit"))
        if not i:
            props.append(element("tblHeader"))
        for j, value in enumerate(row):
            cell = t.cell(i, j)
            cell.width = Cm(widths[j])
            emphasis = (highlight and i == 2) or (finance and i == len(rows)-1)
            fill = NAVY if not i else "D6EEEB" if emphasis else "ECF4FA" if i % 2 else "F6FAFC"
            if area:
                fill = TCE_BLUE if not i else "FFE9D9" if emphasis else "EFF3FB" if i % 2 else "FAFBFD"
            cell._tc.get_or_add_tcPr().append(element("shd", fill=fill))
            p = line(doc, value, 13 if finance else 15, "FFFFFF" if not i else NAVY, i == 0 or emphasis, 2, cell.paragraphs[0])
            p.alignment = WD_ALIGN_PARAGRAPH.RIGHT if i and j and (highlight or finance or j > 1) else WD_ALIGN_PARAGRAPH.LEFT if i and j == 1 else WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_after = Pt(2)


def location_image(r, numbered=False, *, pin_only=False, stations=None):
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
    points = r.local_stations[:5] if numbered else r.rivals
    if stations is not None:
        points = stations
    if pin_only:
        points = []
    occupied = [(mid, mid)]
    font = ImageFont.truetype(str(HERE / "fonts" / "Sarabun-Bold.ttf"), 21)
    for number, (_, row, *_) in enumerate(points, 1):
        x = mid + (float(row["lon"]) - pin.lon) * 2**21 / 360
        dy = (y(pin.lat) - y(float(row["lat"]))) * 2**21 / (2*pi)
        if not numbered:
            dot(x, mid + dy, 9, "#14324B")
            continue
        y0 = mid + dy
        candidates = ((x + dx, y0 + dy) for radius in (0, 38, 76, 114)
                      for dx, dy in ((0, radius), (radius, 0), (0, -radius), (-radius, 0),
                                     (radius, radius), (-radius, radius), (radius, -radius), (-radius, -radius)))
        a, b = next(((a, b) for a, b in candidates if 17 <= a <= side-17 and 17 <= b <= side-17
                     and all((a-u)**2 + (b-v)**2 >= 35**2 for u, v in occupied)), (x, y0))
        occupied.append((a, b))
        draw.line((x, y0, a, b), fill="#14324B", width=3)
        dot(a, b, 16, "#14324B")
        draw.text((a, b), str(number), fill="white", font=font, anchor="mm")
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


def maps(doc, r, numbered=False):
    pin = r.pin
    heading(doc, "ตำแหน่งโครงการและสถานีชาร์จใกล้เคียง")
    # Paired 82 mm frames keep map scale and marker size comparable on A4.
    base = location_image(r, numbered)
    caption = "หมุดส้มคือทำเล" + (" • จุดน้ำเงินคือคู่แข่ง DC" if r.rivals else "")
    if numbered and r.local_stations:
        caption = "หมุดส้มคือทำเล • หมายเลขตรงกับตารางสถานี"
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
        (pin.heatmap.image_stream(), f"Heat Map  |  {layer}  •  กริด {pin.heatmap.resolution_km:g} กม."),
    ]):
        t.columns[j].width = Cm(8.6)
        cell = t.cell(0, j)
        cell.vertical_alignment = 1
        picture(cell.paragraphs[0], stream, 8.2, 8.2)
        line(t.cell(1, j), label, 13, GREY, True, 1).alignment = WD_ALIGN_PARAGRAPH.CENTER
    line(doc, "หมุดฟ้าคือทำเลที่เลือก สีอ่อนถึงม่วงแสดงระดับจากต่ำไปสูงในแผนที่เดียวกัน   •   © OpenStreetMap contributors", 13, GREY)


def brief(doc, r):
    plan, pin = r.proposal, r.pin
    if plan.demand is not None:
        line(doc, ("ขนาดที่แนะนำ   " if plan.ready else "") + plan.description, 17, TCE_BLUE, True)
    maps(doc, r, numbered=True)
    heading(doc, "ประมาณการใช้บริการสถานี")
    if plan.demand is not None:
        rows = [("กรณี", "ดีมานด์/วัน", "รองรับ/วัน", "kWh/วัน", "ครั้งชาร์จ/เดือน")]
        for label, (_, target, _), (_, row) in zip(CASES, plan.cases, plan.rows):
            rows.append((label, f"{target:,.2f}", f"{row['sessions']:,.2f}", f"{row['energy']/365:,.1f}", f"{(row['sessions']*365/12).quantize(1, rounding=ROUND_HALF_UP):,}"))
        table(doc, rows, (2.4, 3.4, 3.4, 3.4, 4.6))
        if plan.basis.startswith("TH-EVI"):
            line(doc, plan.basis.splitlines()[0] + "   •   รายเดือนเฉลี่ยจาก 365 วัน ÷ 12", 14, GREY)
            line(doc, "ความเชื่อมั่น" + plan.confidence, 14, GREY)
        else:
            line(doc, plan.basis, 14, GREY)
    else:
        line(doc, "ยังไม่มีจำนวนครั้งชาร์จฐานสำหรับจุดนี้ ควรสำรวจปริมาณรถและเวลาจอดก่อนประเมินยอดชาร์จ")
    label, audience, action = PROFILES[pin.business]
    heading(doc, "ข้อเสนอสำหรับผู้บริหาร")
    line(doc, f"กลุ่มผู้ใช้หลักคือ{audience}" if pin.business == "general" else f"{label}  —  กลุ่มผู้ใช้หลักคือ{audience}")
    line(doc, plan.conclusion + " เพราะ" + plan.reason if plan.ready else plan.conclusion + "  " + plan.reason, 15)
    if any(row["limited"] for _, row in plan.rows):
        line(doc, "บางกรณีมีความต้องการเกินกำลังบริการ ควรประเมินการเพิ่มช่องจอดก่อนใช้ยอดเป้าหมาย", 14, TEAL)

    if not (r.local_stations or r.pois or pin.business != "general" or pin.site_address
            or pin.demand_note or r.road.get("status") == "section_match"):
        line(doc, "TH-EVI ยังไม่มีข้อมูลพิกัดคู่แข่ง DC ในรัศมี 5 กม. ควรตรวจสอบสถานีในพื้นที่เพิ่มเติม")
        line(doc, action)
        return

    p = line(doc, "ตลาดและการแข่งขันรอบทำเล", 24, NAVY, True, 0)
    p.paragraph_format.page_break_before = True
    line(doc, r.name, 18, GREY)
    if pin.site_address:
        line(doc, pin.site_address, 15, GREY)
    heading(doc, "โอกาสของทำเลและพฤติกรรมการจอด")
    if plan.demand is not None:
        daily = plan.rows[1][1]["sessions"]
        line(doc, f"กรณีฐานคาดว่าจะให้บริการ {daily:,.2f} ครั้งต่อวัน "
                  f"เฉลี่ย {daily / plan.bays:,.1f} ครั้งต่อช่องจอด" if plan.bays > 1
                  else f"กรณีฐานคาดว่าจะให้บริการ {daily:,.2f} ครั้งต่อวันด้วยช่องชาร์จหนึ่งช่อง")
    line(doc, action)
    if pin.demand_note:
        line(doc, "สมมติฐานผู้วิเคราะห์ • " + pin.demand_note, 15)
    if r.pois:
        heading(doc, "จุดสนใจในรัศมี 3 กม.")
        for distance, poi in r.pois[:3]:
            line(doc, f"{poi['name'][:65]}   •   {distance:.2f} กม.", 15)
    heading(doc, "การจราจรและการเข้าถึง")
    if r.road.get("status") == "section_match" and r.road["road_distance_m"] <= traffic.PIN_RADIUS_M:
        counter = r.road["counter"]
        line(doc, f"ทางหลวง {r.road['route']} กม. {counter['km']} มีรถเฉลี่ย {counter['aadt']:,} คัน/วัน "
                  f"ตามข้อมูลกรมทางหลวง ปี 2568 เป็นยอดบนช่วงถนน ไม่ใช่จำนวนรถเข้าพื้นที่", 15)
    else:
        line(doc, "ตรวจปริมาณรถผ่านทั้งสองทิศทาง จุดกลับรถ และระยะเดินจากช่องชาร์จถึงทางเข้า", 15)
    nearby_table(doc, r)


def nearby_table(doc, r):
    heading(doc, "สถานีชาร์จในรัศมี 5 กม.")
    if r.local_stations:
        line(doc, f"พบ {len(r.local_stations)} จุด • แสดง {min(5, len(r.local_stations))} จุดที่ใกล้ที่สุดตามระยะทางตรง", 15)
        rows = [("จุด", "สถานี", "กม.", "kW สูงสุด", "หัว", "ประเภท")]
        for n, (km, _, name, info, status) in enumerate(r.local_stations[:5], 1):
            power = info["max_kw"]
            guns = info["guns"]
            rows.append((str(n), name if len(name) <= 54 else name[:53]+"…", f"{km:.2f}",
                         f"{power:g}" if power else "—", f"{guns:g}" if guns else "—", status))
        table(doc, rows, (1.2, 6.1, 1.8, 2.9, 1.4, 3.8), highlight=False)
        line(doc, "ขีดหมายถึงไม่มีข้อมูล • รายการรอยืนยันใช้ระบุตำแหน่งเท่านั้น ควรตรวจสอบกำลังและหัวชาร์จกับผู้ให้บริการ", 14, GREY)
    if not r.rivals:
        line(doc, "TH-EVI ยังไม่มีข้อมูลพิกัดคู่แข่ง DC ที่ผ่านเกณฑ์ในรัศมี 5 กม. ควรตรวจสอบสถานีในพื้นที่เพิ่มเติม", 15)
    else:
        km, nearest = r.rivals[0]
        line(doc, f"เข้าเกณฑ์คู่แข่ง DC จำนวน {len(r.rivals)} แห่ง จุดใกล้สุดคือ {nearest['name'][:45]} ({km:.2f} กม.) ควรเทียบทางเข้าและเวลารอจริง", 15)
    line(doc, "ที่มา   TH-EVI • ข้อมูลสถานที่และสถานีชาร์จรายจังหวัด • ระยะทางเส้นตรงจากหมุดโครงการ", 13, GREY)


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


def cached_coverage(pin, grid):
    """Use only the server's unexpired Analyst default layer, never a client score."""
    if (pin.province, pin.scenario, pin.mode, grid) != ("Chiang Mai", "base", "urban", 1):
        return None
    raw = analyst_data.recent_map(pin.year)
    if not raw:
        return None
    try:
        data = json.loads(raw)
        if (data["province"], data["year"], data["scenario"], data["mode"],
                data["resolution_km"], data["metadata"]["production_method"]) != (
                pin.province, pin.year, pin.scenario, pin.mode, grid, area_engine.METHOD):
            return None
        dy, dx = data["lat_step_deg"], data["lon_step_deg"]
        i, j = floor(pin.lat / dy), floor(pin.lon / dx)
        # Transport omits fragments of full cells. Recheck ambiguous edges exactly.
        if min(pin.lat-i*dy, (i+1)*dy-pin.lat, pin.lon-j*dx, (j+1)*dx-pin.lon) < 1e-9:
            return None
        if not data["points"]:
            return None
        for point in data["points"]:
            if floor(point["lat"]/dy) != i or floor(point["lon"]/dx) != j:
                continue
            if "coverage_fragments" not in point:
                return True
            return any(s <= pin.lat < n and w <= pin.lon < e
                       for (s, w), (n, e) in point["coverage_fragments"])
        return False
    except (ValueError, TypeError, KeyError, ZeroDivisionError, OverflowError):
        return None


def build(pin, owner, investor=False, *, with_report=False):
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
    pending = []
    if pin.province == "Chiang Mai":
        # Warm the very same cached calls made by Report and station_rows, while
        # checking coverage. Do not mix directory-only stations with DC rivals.
        pending = [
            _reference_pool.submit(spatial.load_pois_for_province, pin.province),
            _reference_pool.submit(spatial.load_competitors_for_province, pin.province, False),
        ]
        if not investor:
            pending.append(_reference_pool.submit(spatial.load_competitors_for_province, pin.province, True))
    if not pin.location_only:
        # Match the Analyst map endpoint. Legacy provinces don't use fixed support cells.
        if area_engine.use_pilot(pin.province, "auto"):
            covered = cached_coverage(pin, grid)
            if covered is None:
                covered = area_engine.contains_pin(pin.lat, pin.lon, pin.province, pin.year,
                                                  pin.scenario, pin.mode, grid)
        else:
            surface = generate_province_heatmap(pin.province, pin.year, pin.scenario, grid, pin.mode, method="auto")
            covered = any(abs(p["lat"] - pin.lat) <= surface["lat_step_deg"] / 2 and
                          abs(p["lon"] - pin.lon) <= surface["lon_step_deg"] / 2 for p in surface["points"])
        if not covered:
            pin = pin.model_copy(update={"location_only": True, "heatmap": None})
    for task in pending[:2]:
        task.result()
    report = OwnerReport(pin)
    if pending and len(pending) > 2:
        # Finish the site forecast concurrently with the broader station inventory.
        _ = report.proposal
        pending[2].result()
    doc = frame(report, owner, investor)
    if investor:
        from .investment_word import render
        render(doc, report)
    else:
        (proposal if owner else brief)(doc, report)
    out = BytesIO()
    doc.save(out)
    return (out.getvalue(), report) if with_report else out.getvalue()


@router.post("/api/analyst/{kind}.docx")
def download_word(kind: Literal["area", "proposal", "investment"], pin: WordPin, user=Depends(analyst_auth.reports)):
    return generate_word(kind, pin, user)


@router.post("/api/analyst/compact/{kind}.docx")
def compact_word(kind: Literal["area", "proposal", "investment"],
                 body: bytes = Body(media_type="application/octet-stream"),
                 user=Depends(analyst_auth.reports)):
    # UTF-8 metadata line followed by the two unmodified PNG streams.
    try:
        metadata, images = body.split(b"\n", 1)
        if len(metadata) > 65536 or len(images) > 4300000:
            raise ValueError
        fields = json.loads(metadata)
        if not isinstance(fields, dict):
            raise ValueError
        n = fields.pop("mapBytes")
        if type(n) is not int or not 0 < n <= len(images):
            raise ValueError
        fields["competition_map"] = b64encode(images[:n]).decode()
        if n < len(images):
            fields["heatmap"]["png_base64"] = b64encode(images[n:]).decode()
        pin = WordPin.model_validate(fields)
    except (ValueError, TypeError, KeyError, ValidationError):
        raise HTTPException(422, "Invalid Word map payload") from None
    return generate_word(kind, pin, user, images[n:])


def compact_archive(content, heatmap):
    # Store shared PNGs verbatim so clients can restore them without re-encoding.
    shared = {"logo": (HERE / "static/tce-logo.png").read_bytes(), "heat": heatmap}
    out = BytesIO()
    spans = []
    with ZipFile(BytesIO(content)) as src, ZipFile(out, "w") as dest:
        for item in src.infolist():
            data = src.read(item)
            key = next((k for k, raw in shared.items() if raw and data == raw), None)
            if key:
                item.compress_type = ZIP_STORED
            dest.writestr(item, data)
            if key:
                spans.append((out.tell() - len(data), key))
    full = out.getvalue()
    pieces, cursor = [], 0
    for start, key in spans:
        pieces.append(full[cursor:start])
        cursor = start + len(shared[key])
    pieces.append(full[cursor:])
    return full, b"".join(pieces), spans


def generate_word(kind, pin, user, heatmap=None):
    start = perf_counter()
    try:
        content, report = build(pin, kind == "proposal", kind == "investment", with_report=True)
    except ValueError as exc:
        raise HTTPException(422, "ข้อมูลแผนที่ไม่เพียงพอสำหรับทำเลนี้") from exc
    headers = {"Cache-Control": "no-store"}
    wire = content
    if heatmap is not None:
        content, wire, spans = compact_archive(content, heatmap)
        headers["X-Word-Spans"] = json.dumps(spans)
        headers["X-Word-SHA256"] = sha256(content).hexdigest()
    built = perf_counter()
    analyst_data.record(user, report.pin, {"area":"word", "proposal":"proposal", "investment":"invest"}[kind], content, report)
    headers["Server-Timing"] = f"build;dur={(built-start)*1000:.1f}, archive;dur={(perf_counter()-built)*1000:.1f}"
    if heatmap is not None:
        return Response(wire, media_type="application/octet-stream", headers=headers)
    return Response(content, media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    headers={**headers, "Content-Disposition":
                             f'attachment; filename="TH-EVI-{kind}-{pin.lat:.5f}-{pin.lon:.5f}.docx"'})
