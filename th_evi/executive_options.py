"""Executive sales attachment. Both exports use one editable document."""
from dataclasses import replace
from pathlib import Path

import tempfile

from docx import Document
from docx.shared import Pt, Mm, RGBColor
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

from .owner_area_report import _projection_rows, _report_station_spec, _safe_filename

NAVY = "112C51"
BLUE = "1938A0"
GREY = "425875"
ORANGE = "C54913"


from io import BytesIO
from functools import lru_cache
from math import cos, radians
from PIL import Image, ImageDraw, ImageFont
from .owner_area_report import _tile_basemap_image, _choose_tile_zoom
from .spatial import load_competitors_for_province


FONTS = Path(__file__).parent / "fonts"

def font(size, bold=False):
    return ImageFont.truetype(str(FONTS / ("Sarabun-Bold.ttf" if bold else "Sarabun-Regular.ttf")), size)


def png(im):
    out = BytesIO()
    im.save(out, "PNG")
    out.seek(0)
    return out


@lru_cache(maxsize=8)
def base(bounds):
    zoom = _choose_tile_zoom(*bounds, preferred_zoom=15, min_zoom=9, max_tiles=16)
    return _tile_basemap_image(*bounds, zoom=zoom, width=800, height=460)


def area_map(req, rivals):
    rows = load_competitors_for_province(req.province, include_nationwide_kml=False)
    coords = [(req.lat, req.lon)]
    for rival in rivals:
        r = next(x for x in rows if x.get("name") == rival["name"] and x.get("lat") and x.get("lon"))
        coords.append((float(r["lat"]), float(r["lon"])))
    ys, xs = zip(*coords)
    y, x = (max(ys)+min(ys))/2, (max(xs)+min(xs))/2
    ratio = 800/460/cos(radians(y))
    dy = max(.006, (max(ys)-min(ys))*.68, (max(xs)-min(xs))*.68/ratio)
    dx = dy*ratio
    try:
        bg = base((y-dy,y+dy,x-dx,x+dx))
        credit = "© OpenStreetMap contributors"
    except (OSError, RuntimeError):
        bg = Image.new("RGB", (800,460), "#E2ECF4")
        grid = ImageDraw.Draw(bg)
        for i in range(0,800,60):
            grid.line((i,0,i,460), fill="white")
            grid.line((0,i,800,i), fill="white")
        credit = "ผังพิกัด • ทิศเหนืออยู่ด้านบน"
    im = Image.new("RGB",(1650,460),"#F1F5FA")
    im.paste(bg)
    draw = ImageDraw.Draw(im)
    def pin(u,v,i):
        draw.ellipse((u-24,v-24,u+24,v+24),fill="#"+(BLUE if i else ORANGE),outline="white",width=4)
        draw.text((u,v-2),str(i or "A"),font=font(27,True),anchor="mm",fill="white")
    for i,(lat,lon) in reversed(list(enumerate(coords))):
        pin(round(400+(lon-x)*400/dx),round(230-(lat-y)*230/dy),i)
    draw.rectangle((0,427,354,460),fill="white")
    draw.text((8,428),credit,font=font(21),fill="#"+NAVY)
    pin(859,56,0)
    draw.text((904,35),"จุดติดตั้งที่เสนอ",font=font(32,True),fill="#"+ORANGE)
    for i,r in enumerate(rivals,1):
        v=52+i*111
        pin(859,v,i)
        draw.text((904,v-41),r["name"][:33],font=font(31,True),fill="#"+NAVY)
        power="รอยืนยัน" if r["power_is_assumed"] else f"{r['max_kw']:g} kW"
        draw.text((904,v+7),f"{r['distance_km']:.2f} กม.    /    {power}",font=font(29),fill="#"+GREY)
    return png(im)


def bars(values):
    im=Image.new("RGB",(1650,245),"#F1F5FA")
    draw=ImageDraw.Draw(im)
    scale=max(1,max(v for _,v in values))
    for i,(label,value) in enumerate(values):
        y=67+110*i
        draw.text((34,y),label,font=font(35,True),anchor="lm",fill="#"+NAVY)
        draw.rectangle((370,y-26,1350,y+26),fill="#DBE5F0")
        draw.rectangle((370,y-26,370+round(980*value/scale),y+26),fill="#"+(BLUE if i else "5683AA"))
        draw.text((1605,y),f"{value:,.1f}".removesuffix(".0"),font=font(42,True),anchor="rm",fill="#"+NAVY)
    return png(im)


def options(req):
    if req.report_type != "owner-area-analysis" or not req.dwell_minutes:
        raise ValueError("โปรดเลือกแบบจำลองตลาดสดและระบุเวลาจอด")
    spec = _report_station_spec(req)
    primary = spec.total_site_kw
    sizes = [primary]
    if req.option_mode == "comparison":
        if req.comparison_kw in (None, primary):
            raise ValueError("เลือกเครื่องต่างขนาดกันสองรายการ")
        sizes.append(req.comparison_kw)
    if any(k not in (30, 60, 120, 180) for k in sizes) or spec.guns != (1 if primary == 30 else 2):
        raise ValueError("เลือกขนาด 30, 60, 120 หรือ 180 kW หนึ่งตู้")
    first = _projection_rows(replace(req, end_year=req.start_year))[0]
    if first.get("eligibility_status") in ("rejected", "ineligible"):
        raise ValueError("กรุณายืนยันพื้นที่ก่อนจัดทำข้อเสนอ")
    return first, [c for c in first["option_results"] if c["kw"] in sizes]


def build(req):
    first, choices = options(req)
    doc = Document()
    sec = doc.sections[0]
    sec.page_height, sec.page_width = Mm(297), Mm(210)
    sec.left_margin = sec.right_margin = Mm(19)
    sec.top_margin, sec.bottom_margin = Mm(19), Mm(17)
    normal = doc.styles["Normal"]
    normal.paragraph_format.space_after = Pt(0)
    normal.font.name = "Tahoma"
    normal.element.rPr.rFonts.set(qn("w:cs"), "Tahoma")

    def write(p, text, size=11, color=NAVY, bold=False, before=0, after=0, align=0):
        p.alignment = align
        f = p.paragraph_format
        f.space_before, f.space_after, f.line_spacing = Pt(before), Pt(after), Pt(size*1.57)
        r = p.add_run(str(text))
        r.font.size, r.font.color.rgb, r.bold = Pt(size), RGBColor.from_string(color), bold
        for tag, val in [("szCs", str(int(size*2))), ("bCs", "1" if bold else "0")]:
            e = OxmlElement("w:"+tag)
            e.set(qn("w:val"), val)
            r._element.get_or_add_rPr().append(e)

    def line(text, *args, **kwargs):
        write(doc.add_paragraph(), text, *args, **kwargs)

    def section(text):
        line(text, 12, BLUE, True, 8, 3)

    def table(rows, widths, focus=()):
        t = doc.add_table(rows=0, cols=len(widths))
        t.autofit = False
        for col, w in zip(t.columns, widths):
            col.width = Mm(w)
        for i, row in enumerate(rows):
            cells = t.add_row().cells
            for j, (cell, value) in enumerate(zip(cells, row)):
                cell.width = Mm(widths[j])
                sh = OxmlElement("w:shd")
                sh.set(qn("w:fill"), NAVY if not i else "DFECFF" if i in focus else "F0F4FA" if i%2 else "FAFBFD")
                cell._tc.get_or_add_tcPr().append(sh)
                write(cell.paragraphs[0], value, 10, "FFFFFF" if not i else NAVY,
                      not i or i in focus, 3, 3, 2 if j else 0)

    footer = sec.footer.paragraphs[0]
    write(footer, "TCE     /     AREA ANALYSIS                                     เอกสารประกอบใบเสนอราคา     •     ", 9, GREY)
    field = OxmlElement("w:fldSimple")
    field.set(qn("w:instr"), "PAGE")
    footer._p.append(field)
    a, b = choices[0], choices[-1]
    pair = len(choices) == 2
    delta = round(b["daily_kwh"] - a["daily_kwh"], 1)
    name = req.site_name or (first["top_pois"][0]["name"] if first.get("top_pois") else req.province)
    province = {"Phayao":"พะเยา"}.get(req.province, req.province)
    doc.core_properties.title = name
    logo = Path(__file__).parent/"static"/"tce-logo.png"
    doc.add_picture(str(logo), width=Mm(25))
    line("01    /    SITE REVIEW      •      ปีฐาน " + str(req.start_year+543), 10, ORANGE, True, 5)
    line(name, 20, NAVY, True)
    line(f"จังหวัด{province}     |     {req.lat:.6f}, {req.lon:.6f}     |     สถานีชาร์จรถยนต์ไฟฟ้า DC", 10, GREY)
    section("ข้อพิจารณาสำหรับผู้บริหาร")
    if pair:
        line(f"เมื่อจอดซื้อสินค้า {req.dwell_minutes:g} นาที เครื่อง {b['kw']} kW จ่ายพลังงานได้มากกว่าเครื่อง {a['kw']} kW "
             f"ประมาณ {delta*30:,.0f} kWh ต่อเดือน จำนวนครั้งที่ให้บริการต่างกันเฉลี่ย "
             f"{b['raw_served']-a['raw_served']:.2f} ครั้งต่อวัน")
    else:
        line(f"เสนอเครื่อง DC {a['kw']} kW หนึ่งตู้ {a['ports']} หัวชาร์จ สำหรับผู้ที่จอดซื้อสินค้าประมาณ {req.dwell_minutes:g} นาที "
             f"คาดว่าจะให้บริการได้ {a['raw_served']:.2f} ครั้งต่อวัน")
    section("การใช้บริการที่คาดไว้ในปีแรก")
    table([["เครื่องชาร์จ", "ครั้ง/วัน", "kWh/ครั้ง", "kWh/เดือน"]]+[
        [f"DC {c['kw']} kW", f"{c['raw_served']:.2f}", f"{c['energy']:.2f}", f"{c['daily_kwh']*30:,.0f}"] for c in choices],
        [49, 35, 39, 49])
    line("คิดจากการให้บริการ 30 วันต่อเดือน รายละเอียดการเปรียบเทียบอยู่ในหน้าถัดไป" if pair else "คิดจากการให้บริการ 30 วันต่อเดือน", 9, GREY, False, 4)
    section("ลูกค้าและการเข้าถึง")
    line("กลุ่มเป้าหมายหลักคือผู้ที่เดินทางมาซื้อสินค้าในตลาดอยู่แล้ว จุดชาร์จใกล้ทางเดินเข้าตลาดช่วยให้ลูกค้าเสียบชาร์จแล้วไปซื้อสินค้าได้ทันที ส่วนผู้ค้าและคนในชุมชนมีโอกาสกลับมาใช้ซ้ำหากเข้าถึงช่องจอดได้สะดวก")
    section("สถานีชาร์จใกล้เคียง")
    rivals = sorted(first["competition_weights"], key=lambda r:r["distance_km"])[:3]
    doc.add_picture(area_map(req,rivals),width=Mm(171))
    line("ระยะทางแนวตรงจากจุดเสนอ • กำลังตามข้อมูลสถานี โปรดตรวจสอบเวลาเปิดและสิทธิ์เข้าใช้บริการ",9,GREY,False,3)
    section("ข้อเสนอสำหรับทำเลนี้")
    primary = _report_station_spec(req).total_site_kw
    selected = next(c for c in choices if c["kw"] == primary)
    if pair and selected == b and delta > 0:
        line(f"เสนอให้พิจารณา {primary:g} kW เป็นทางเลือกหลักด้านการให้บริการ เมื่อมีรถใช้พร้อมกันทั้งสองช่อง แต่ละคันรับกำลังได้สูงสุด {primary/2:g} kW จึงเหมาะกับลูกค้าที่มีเวลาจอดจำกัด")
    else:
        line(f"เสนอให้พิจารณา {primary:g} kW สำหรับลูกค้าที่จอดซื้อสินค้า คาดว่าจะจ่ายไฟเฉลี่ย {selected['energy']:.2f} kWh ต่อครั้ง ควรตรวจสอบว่าเวลาจอดจริงเพียงพอกับพลังงานที่ลูกค้าต้องการ")
    doc.add_page_break()
    line("02    /    CHARGER OPTIONS      •      "+name, 10, ORANGE, True)
    line("เปรียบเทียบเครื่องชาร์จ" if pair else "รายละเอียดเครื่องชาร์จ", 19, NAVY, True, 3, 3)
    line(f"หนึ่งตู้ต่อทางเลือก  •  เวลาจอด {req.dwell_minutes:g} นาที  •  เปิดบริการ {req.station_operating_hours:g} ชั่วโมงต่อวัน",10,GREY,False,0,10)
    if pair:
        section("พลังงานที่คาดว่าจะจ่ายได้ต่อเดือน (kWh)")
        values = [(f"DC {c['kw']} kW", c['daily_kwh']*30) for c in choices]
    else:
        section("เวลาเติมไฟ 25 kWh ต่อคันตามกำลังเต็มพิกัด (นาที)" if a["ports"]>1 else "เวลาเติมไฟต่อคันตามกำลังเต็มพิกัด (นาที)")
        values = [(f"ใช้ {n} หัวพร้อมกัน" if n>1 else "ใช้ 1 หัว",1500/min(req.vehicle_kw,a["kw"]/n)) for n in range(1,a["ports"]+1)]
        if a["ports"] == 1:
            values = [(f"เติม {k} kWh",60*k/min(req.vehicle_kw,a["kw"])) for k in (15,25)]
    doc.add_picture(bars(values), width=Mm(171))
    line("", 3)
    metrics = [
        ("กำลังเครื่อง", lambda c:f"DC {c['kw']} kW"),
        ("จำนวนหัวชาร์จ", lambda c:str(c["ports"])),
        ("กำลังต่อหัวเมื่อใช้ครบทุกหัว", lambda c:f"{c['kw']/c['ports']:g} kW"),
        ("เวลาจ่ายไฟ 25 kWh ต่อคันเมื่อใช้ครบทุกหัว¹", lambda c:f"{1500/min(req.vehicle_kw,c['kw']/c['ports']):g} นาที"),
        ("จำนวนครั้งที่ให้บริการต่อวัน", lambda c:f"{c['raw_served']:.2f}"),
        ("พลังงานเฉลี่ยต่อครั้ง", lambda c:f"{c['energy']:.2f} kWh"),
        ("พลังงานต่อวัน", lambda c:f"{c['daily_kwh']:,.1f} kWh"),
        ("พลังงานต่อเดือน", lambda c:f"{c['daily_kwh']*30:,.0f} kWh"),
        ("พลังงานต่อปี", lambda c:f"{int(c['daily_kwh']*365+.5):,} kWh")]
    table([[title]+[fn(c) for c in choices] for title,fn in metrics], [80,46,46] if pair else [100,72], [7])
    line("¹ เวลาทางทฤษฎีเมื่อแบ่งกำลังเท่ากันและรถรับไฟได้คงที่ คิดปีละ 365 วัน",9,GREY,False,4)
    section("แนวทางพิจารณาใบเสนอราคา")
    if pair:
        line(f"หากต้องการจำกัดงบเริ่มต้น ให้ใช้ราคา {a['kw']} kW เป็นฐานเปรียบเทียบ หากต้องการจ่ายไฟได้มากขึ้นเมื่อมีรถใช้พร้อมกัน ให้พิจารณา {b['kw']} kW ซึ่งเพิ่มพลังงานได้ประมาณ {delta*365:,.0f} kWh ต่อปี" + (f" หรือ {delta/a['daily_kwh']:.1%}" if a["daily_kwh"] else ""))
        line("นำส่วนต่างราคาเครื่องและงานระบบไฟฟ้ามาเทียบกับกำไรส่วนเพิ่มจากพลังงานที่คาดว่าจะจ่ายได้ ก่อนอนุมัติขนาดเครื่อง",11,NAVY,False,5)
    else:
        line(f"จัดช่องจอดเฉพาะ {a['ports']} ช่อง พร้อมป้ายจากทางเข้าตลาด ตรวจสอบกำลังไฟคงเหลือและระยะเดินสายให้ตรงกับขอบเขตในใบเสนอราคา")
    section("สิ่งที่ควรยืนยันก่อนติดตั้ง")
    line("สำรวจเวลาจอดจริงช่วงเช้าและเย็นทั้งวันธรรมดาและวันหยุด ตรวจว่ารถเข้าถึงจุดชาร์จได้ตลอดช่วงเปิดบริการ หลังเปิดใช้งานให้ติดตามจำนวนครั้งที่หัวเต็มและพลังงานต่อครั้งเพื่อวางแผนขยาย")
    section("ฐานการประเมิน")
    source = "ยอดสำรวจที่ผู้ใช้ระบุ" if req.observed_market_sessions else "แบบจำลองพื้นที่"
    line(f"ความต้องการรวมจาก{source} {first['gross_area_demand_sessions']:.1f} ครั้งต่อวัน ประเมินร่วมกับสถานีอื่น {len(first['competition_weights'])} แห่ง สมมติว่ารถรับไฟได้สูงสุด {req.vehicle_kw:g} kW เครื่องพร้อมใช้งาน {req.station_availability:.0%} และลูกค้าไม่รอเมื่อหัวเต็ม",10,GREY)
    evidence = ("ใช้รูปแบบการชาร์จจาก Meta Mall เชียงใหม่ เดือนกรกฎาคม 2569 จำนวน 840 รายการ" if req.use_order_profile else
                "ใช้ค่าเฉลี่ย Meta Mall เชียงใหม่ กันยายน–พฤศจิกายน 2569" if req.use_meta_energy else f"ใช้เป้าหมาย {req.avg_kwh_per_session:g} kWh ต่อครั้ง")
    line(evidence+" ผลประมาณการอาจเปลี่ยนตามเวลาจอดและจำนวนผู้ใช้จริงในพื้นที่",10,GREY,False,4)
    if req.note:
        line(req.note,10,GREY,False,4)
    return doc


def export(req, root, pdf=False):
    root.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(dir=root))
    path = folder / (_safe_filename(req.site_name or "TCE") + "_" + req.option_mode + ".docx")
    doc = build(req)
    if pdf:
        path = path.with_suffix(".pdf")
        render_pdf(doc, path)
    else:
        doc.save(path)
    return path


def render_pdf(doc, path):
    """Render the same Word paragraphs, tables and pictures using embedded Thai fonts."""
    from fpdf import FPDF
    from docx.table import Table
    pdf = FPDF(format="A4")
    pdf.set_margins(19, 17, 19)
    pdf.set_auto_page_break(False)
    pdf.set_title(doc.core_properties.title)
    for style, weight in [("", "Regular"), ("B", "Bold")]:
        pdf.add_font("Sarabun", style, str(FONTS / f"Sarabun-{weight}.ttf"))
    pdf.set_text_shaping(True)

    def page():
        pdf.add_page()
        pdf.set_font("Sarabun", "", 9)
        pdf.set_text_color("#"+GREY)
        pdf.set_y(279)
        pdf.cell(172, 6, f"TCE    /    AREA ANALYSIS                   เอกสารประกอบใบเสนอราคา     •     {pdf.page_no()}")
        pdf.set_y(17)

    def style(run):
        pdf.set_font("Sarabun", "B" if run.bold else "", run.font.size.pt)
        pdf.set_text_color("#"+str(run.font.color.rgb))

    page()
    for block in doc.iter_inner_content():
        if isinstance(block, Table):
            widths = [c.width.mm for c in block.columns]
            for row in block.rows:
                y = pdf.y
                height = 8
                for j, cell in enumerate(row.cells):
                    run = cell.paragraphs[0].runs[0]
                    style(run)
                    height = max(height, 3+5*len(pdf.multi_cell(widths[j],5,run.text,wrapmode="CHAR",dry_run=True,output="LINES")))
                x = 19
                for j, cell in enumerate(row.cells):
                    p = cell.paragraphs[0]
                    style(p.runs[0])
                    pdf.set_fill_color("#"+cell._tc.tcPr.find(qn("w:shd")).get(qn("w:fill")))
                    pdf.rect(x,y,widths[j],height,"F")
                    pdf.set_xy(x,y+1.5)
                    pdf.multi_cell(widths[j],5,p.text,align="R" if j else "L",wrapmode="CHAR")
                    x += widths[j]
                pdf.set_y(y+height)
        elif block._p.xpath('.//w:br[@w:type="page"]'):
            if pdf.page_no() == 1:
                page()
        elif block._p.xpath(".//a:blip"):
            ref = block._p.xpath(".//a:blip")[0].get(qn("r:embed"))
            width = int(block._p.xpath(".//wp:extent")[0].get("cx"))/36000
            pdf.image(BytesIO(doc.part.related_parts[ref].blob),w=width)
        elif block.text:
            run = block.runs[0]
            style(run)
            f = block.paragraph_format
            pdf.ln(f.space_before.mm)
            pdf.multi_cell(172,run.font.size.pt*.55,block.text,align="L",wrapmode="CHAR",new_x="LMARGIN")
            pdf.ln(f.space_after.mm)
        if pdf.y > 277:
            raise ValueError("เนื้อหาเกินสองหน้า กรุณาย่อชื่อหรือหมายเหตุ")
    pdf.output(str(path))
