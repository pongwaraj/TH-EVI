"""In-memory TCE Area Analysis, based on the R7F2 ten-year report."""
from io import BytesIO
from pathlib import Path

from docx import Document
from docx.enum.text import WD_TAB_ALIGNMENT
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from PIL import Image

NAVY = "15314B"
TEAL = "155C68"
MUTED = "536475"


def _station_photo(doc):
    """Word picture content control. Its blank holder is replaced on insert."""
    # A faint frame identifies the empty space even in viewers without SDT support.
    frame = Image.new("RGB", (1700, 750), "#D6E1E6")
    frame.paste("white", (2, 2, 1698, 748))
    stream = BytesIO()
    frame.save(stream, "PNG")
    stream.seek(0)
    p = doc.add_paragraph()
    p.alignment = 1
    p.paragraph_format.line_spacing = 1
    p.paragraph_format.keep_with_next = True
    shape = p.add_run().add_picture(stream, width=Cm(17), height=Cm(7.5))
    shape._inline.docPr.set("descr", "ภาพสถานีชาร์จ")
    # Word uses a drawing with explicit extents inside an empty picture control.
    control = OxmlElement("w:sdt")
    props = OxmlElement("w:sdtPr")
    for name, value in (("alias", "ภาพสถานีชาร์จ"), ("tag", "station_photo"), ("id", "4061201"),
                        ("showingPlcHdr", None), ("picture", None)):
        prop = OxmlElement("w:" + name)
        if value is not None:
            prop.set(qn("w:val"), value)
        props.append(prop)
    control.append(props)
    content = OxmlElement("w:sdtContent")
    control.append(content)
    p._p.addprevious(control)
    content.append(p._p)


def _font(style, size, color, bold=False):
    style.font.name = "Leelawadee UI"
    style.font.size = Pt(size)
    style.font.bold = bold
    style.font.italic = False
    style.font.color.rgb = RGBColor.from_string(color)
    props = style.element.get_or_add_rPr()
    for attr in ("asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme"):
        props.rFonts.attrib.pop(qn("w:" + attr), None)
    for script in ("cs", "eastAsia"):
        props.rFonts.set(qn("w:" + script), "Leelawadee UI")
    for name, value in (("szCs", int(size*2)), ("bCs", int(bold)), ("iCs", 0)):
        el = props.find(qn("w:" + name))
        if el is None:
            el = OxmlElement("w:" + name)
            props.append(el)
        el.set(qn("w:val"), str(value))


def _link(p, text, url, size=10):
    run = p.add_run(text)
    if not url or not url.startswith(("https://", "http://")):
        return
    _font(run, size, TEAL)
    run.underline = True
    link = OxmlElement("w:hyperlink")
    link.set(qn("r:id"), p.part.relate_to(url, RT.HYPERLINK, is_external=True))
    link.append(run._r)
    p._p.append(link)


def _document(req, site, date):
    doc = Document()
    doc.core_properties.author = "TCE"
    doc.core_properties.title = "วิเคราะห์ศักยภาพพื้นที่ " + site
    doc.core_properties.comments = ""
    section = doc.sections[0]
    section.page_width, section.page_height = Cm(21), Cm(29.7)
    section.left_margin = section.right_margin = Cm(1.85)
    section.top_margin, section.bottom_margin = Cm(2.3), Cm(1.85)
    section.header_distance = section.footer_distance = Cm(.65)
    for name, size, color, bold, before, after in [
        ("Normal", 12, "253D51", False, 0, 8), ("Title", 22, NAVY, True, 0, 5),
        ("Heading 1", 20, NAVY, True, 0, 12), ("Heading 2", 14, TEAL, True, 12, 6),
        ("Caption", 10.5, MUTED, False, 4, 5),
    ]:
        style = doc.styles[name]
        _font(style, size, color, bold)
        fmt = style.paragraph_format
        fmt.space_before, fmt.space_after, fmt.line_spacing = Pt(before), Pt(after), 1.14
        for el in style.element.xpath("./w:pPr/w:pBdr"):
            el.getparent().remove(el)
    header = section.header.paragraphs[0]
    footer = section.footer.paragraphs[0]
    for p in (header, footer):
        p.style = "Normal"
        p.paragraph_format.tab_stops.add_tab_stop(Cm(17.25), WD_TAB_ALIGNMENT.RIGHT)
        p.paragraph_format.space_after = Pt(0)
    header.add_run().add_picture(str(Path(__file__).parent/"static"/"tce-logo.png"), width=Cm(2))
    ref = f"ประกอบใบเสนอราคาเลขที่ {req.quotation}" if req.quotation else "รายงานวิเคราะห์ทำเลสถานีชาร์จ"
    _font(header.add_run("\t" + ref), 10, TEAL, True)
    months = "มกราคม กุมภาพันธ์ มีนาคม เมษายน พฤษภาคม มิถุนายน กรกฎาคม สิงหาคม กันยายน ตุลาคม พฤศจิกายน ธันวาคม".split()
    _font(footer.add_run(f"TCE      {date.day} {months[date.month-1]} {date.year+543}\tหน้า  "), 10, MUTED)
    for field in ("PAGE", "NUMPAGES"):
        if field == "NUMPAGES":
            _font(footer.add_run("  จาก  "), 10, MUTED)
        element = OxmlElement("w:fldSimple")
        element.set(qn("w:instr"), field)
        footer._p.append(element)
    return doc


def _table(doc, widths, rows, numeric_from=99, totals=False, *, padding=5, size=10.5):
    table = doc.add_table(rows=0, cols=len(widths))
    table.autofit = False
    for column, width in zip(table.columns, widths):
        column.width = Cm(width)
    for i, values in enumerate(rows):
        row = table.add_row()
        props = row._tr.get_or_add_trPr()
        props.append(OxmlElement("w:cantSplit"))
        if not i:
            props.append(OxmlElement("w:tblHeader"))
        last = totals and i == len(rows)-1
        for j, (cell, width, value) in enumerate(zip(row.cells, widths, values)):
            cell.width = Cm(width)
            cell.vertical_alignment = 1
            shade = OxmlElement("w:shd")
            shade.set(qn("w:fill"), NAVY if not i else "D6EEEA" if last else "EDF4F6" if i%2 else "F8FAFB")
            cell._tc.get_or_add_tcPr().append(shade)
            p = cell.paragraphs[0]
            p.alignment = 2 if j >= numeric_from else 0
            p.paragraph_format.space_before = p.paragraph_format.space_after = Pt(padding)
            p.paragraph_format.line_spacing = 1.02
            if isinstance(value, tuple):
                _link(p, *value, size=size)
            else:
                run = p.add_run(f"{value:,}" if isinstance(value, int) else str(value))
                _font(run, size if i else 10, NAVY if i else "FFFFFF", not i or last)


def _image(doc, stream, height, title):
    stream.seek(0)
    with Image.open(stream) as img:
        width = min(17.3, height * img.width / img.height)
    stream.seek(0)
    p = doc.add_paragraph()
    p.alignment = 1
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.keep_with_next = True
    shape = p.add_run().add_picture(stream, width=Cm(width))
    shape._inline.docPr.set("descr", title)


def _number(value):
    return f"{value:,.2f}".rstrip("0").rstrip(".")


def _page(doc, title):
    doc.add_heading(title, 1).paragraph_format.page_break_before = True


def _overview(doc, req, point, forecast, snapshot, site, spec):
    plan = req.plan
    doc.add_paragraph("วิเคราะห์ศักยภาพทำเลสถานีชาร์จรถไฟฟ้า", "Title")
    _font(doc.add_paragraph().add_run(site), 14 if len(site) > 55 else 16, TEAL, True)
    if req.customer:
        doc.add_paragraph("เสนอ  " + req.customer)
    doc.add_paragraph(req.address or "จังหวัด" + point["thai"], "Caption")
    coords = f"{req.lat:.6f}, {req.lon:.6f}"
    _link(doc.add_paragraph(style="Caption"), "เปิดตำแหน่งใน Google Maps    " + coords,
          "https://www.google.com/maps/search/?api=1&query=" + coords.replace(" ", ""))
    doc.add_heading("บทสรุปสำหรับผู้บริหาร", 2)
    doc.add_paragraph(spec)
    demand = f"{_number(plan.demand)} คันต่อวัน"
    estimate = f"{_number(point['net'])} ครั้งต่อวัน"
    if float(plan.demand) == point["net"]:
        doc.add_paragraph(f"คาดว่าจะมีการชาร์จสุทธิ {estimate} ในปีแรก โดยนับการแวะชาร์จหนึ่งครั้งต่อคัน")
    else:
        doc.add_paragraph(f"ความต้องการชาร์จสุทธิจากทำเลอยู่ที่ประมาณ {estimate}\nประมาณการรายได้ใช้เป้าหมายของโครงการที่ {demand} ในปีแรก")
    first = forecast["rows"][0]
    if forecast["constrained_year"] == 1:
        doc.add_paragraph(f"ขนาดสถานีรองรับได้ประมาณ {forecast['capacity']:g} คันต่อวัน "
                          + ("จึงจำกัดยอดขายตามกำลังบริการ" if plan.limit_capacity else "การให้บริการตามเป้าต้องเพิ่มความจุสถานี"))
    _table(doc, [5.4, 5.6, 6.3], [
        ["เงินลงทุนเริ่มต้น", "รายได้ค่าชาร์จปีแรก", "ระยะคืนทุนโดยประมาณ"],
        [f"{_number(plan.capex)} บาท", f"{first[3]:,} บาท", forecast["payback"]]
    ], totals=True, size=11.5)
    doc.add_heading("แผนที่ความต้องการชาร์จรอบโครงการ", 2)
    compact = len(site) + len(req.customer) + len(req.address) > 165
    _image(doc, snapshot, 7.8 if compact else 9.4, "Heat Map และหมุดโครงการ " + site)
    p = doc.add_paragraph(style="Caption")
    p.add_run("ต่ำ  ")
    for color in ("FFF3BF", "FFD166", "F8961E", "EF476F", "B5179E", "7B2CBF"):
        run = p.add_run("\u00a0\u00a0\u00a0")
        shade = OxmlElement("w:shd")
        shade.set(qn("w:fill"), color)
        run._r.get_or_add_rPr().append(shade)
    p.add_run(f"  สูง      สีแสดงความต้องการเปรียบเทียบในพื้นที่ กริด {int(req.resolution_km * 1000)} เมตร หมุดแสดงตำแหน่งโครงการ")
    if point["province"] in {"Chiang Mai", "เชียงใหม่"}:
        p.add_run(" · เฉพาะสันทราย สีฟ้าอ่อนแสดงความเข้ม 10% ถึงต่ำกว่า 30%")
    if point["province"] == "Phayao":
        p.add_run(" · สีฟ้าอ่อนแสดงความเข้มตั้งแต่ 10% ถึงต่ำกว่า 30%")
    p = doc.add_paragraph("แผนที่ TH-EVI    ", "Caption")
    _link(p, "© OpenStreetMap contributors", "https://www.openstreetmap.org/copyright")



def _market(pois):
    categories = " ".join(str(p["category"]) for p in pois)
    audiences = []
    for keys, target in [
        (("hotel",), "ผู้เข้าพักโรงแรม"),
        (("tourism",), "นักท่องเที่ยว"),
        (("market","lifestyle","retail","mall"), "ผู้แวะซื้อสินค้าและรับประทานอาหาร"),
        (("transport","travel"), "ผู้เดินทางต่อและรถรับส่งผู้โดยสาร"),
        (("hospital","health"), "ผู้ใช้บริการโรงพยาบาลและบุคลากรทางการแพทย์"),
        (("education","university"), "บุคลากรและผู้มาติดต่อสถานศึกษา"),
    ]:
        if any(key in categories for key in keys):
            audiences.append(target)
    return " รวมถึง".join(audiences[:2]) or "ผู้ใช้รถ EV ในชุมชนและผู้ที่เดินทางผ่านพื้นที่"


def _location(doc, point, plan):
    _page(doc, "กลุ่มลูกค้าและการแข่งขันในพื้นที่")
    pois = point["pois"][:5]
    doc.add_heading("ผู้ใช้บริการและจุดหมายใกล้โครงการ", 2)
    doc.add_paragraph("กลุ่มเป้าหมายหลักคือ" + _market(pois))
    if pois:
        names = {"nimman_commercial_spine": "ย่านการค้านิมมานเหมินท์",
                 "wat_yai_phitsanulok": "วัดพระศรีรัตนมหาธาตุ (วัดใหญ่)",
                 "phitsanulok_night_bazaar": "ไนท์บาซาร์พิษณุโลก"}
        places = [f"{names.get(p.get('poi_id'), p['name'])} ({p['distance_km']:.2f} กม.)" for p in pois[:3]]
        doc.add_paragraph("จุดหมายใกล้โครงการ ได้แก่ " + " และ ".join(filter(None, [", ".join(places[:-1]), places[-1]])))
    doc.add_heading("การเดินทางเข้าสู่สถานี", 2)
    road = point.get("traffic") or {}
    if road.get("counter") and road.get("weight"):
        doc.add_paragraph(f"จุดนับบนทางหลวงหมายเลข {road['route']} ปี {road['year_be']} มีปริมาณจราจรเฉลี่ย "
                          f"{road['counter']['aadt']:,} คันต่อวัน ตัวเลขนี้เป็นปริมาณรถบนแนวถนน")
    elif road.get("route"):
        doc.add_paragraph(f"แนวถนนหมายเลข {road['route']} อยู่ห่างจากจุดโครงการประมาณ {road['road_distance_m']:,.0f} เมตรในแนวตรง")
    if point.get("access"):
        doc.add_paragraph("\n".join(item for item in point["access"]["note"].split(" · ") if "รอสำรวจ" not in item))
    else:
        doc.add_paragraph("ควรปักหมุดทางเข้ารถยนต์ในแอปชาร์จและติดป้ายก่อนถึงจุดเลี้ยว เพื่อให้ผู้ขับขี่เข้าถึงช่องชาร์จได้ในครั้งแรก")
    stations = [s for s in point["stations"] if s["confirmed"]]
    doc.add_heading("สถานีชาร์จ DC ใกล้โครงการ", 2)
    if stations:
        rows = [["สถานี", "เครือข่าย", "ระยะตรง\nกม.", "สูงสุด\nkW", "รวมสถานี\nkW", "หัวชาร์จ\nDC"]]
        aliases = {"EV charging EV EGAT (ONE Nimman Carpark)": "ลานจอดรถ One Nimman",
                   "On-ion EV Charger (MAYA Shopping Mall)": "ศูนย์การค้าเมญ่า",
                   "Super EV Hub Chiang Mai Cultural Center": "ศูนย์วัฒนธรรมเชียงใหม่"}
        for s in stations:
            name = aliases.get(s["name"], s["name"])
            rows.append([(name, s["url"]), s["network"], f"{s['distance']:.2f}",
                         _number(s["kw"]) if s["kw"] else "—",
                         _number(s["site_kw"]) if s["site_kw"] else "—", s["guns"] or "—"])
        widths = [5.4, 3.4, 2.2, 1.8, 2.5, 2]
        for j in (5, 4, 3):
            if all(row[j] == "—" for row in rows[1:]):
                widths[0] += widths.pop(j)
                for row in rows:
                    row.pop(j)
        _table(doc, widths, rows, 2, size=10, padding=6)
        note = "ระยะทางวัดเป็นเส้นตรงจากโครงการ จำนวนหัวชาร์จที่ติดตั้งอาจต่างจากจำนวนรถที่ชาร์จพร้อมกันได้"
        if any("—" in row for row in rows[1:]):
            note += " เครื่องหมาย — หมายถึงไม่มีข้อมูลยืนยัน"
        doc.add_paragraph(note, "Caption")
    else:
        doc.add_paragraph("ข้อมูลในรัศมี 12 กม. ยังไม่เพียงพอสำหรับเปรียบเทียบกำลังของสถานี DC ควรสำรวจสถานีตามเส้นทางที่ลูกค้าใช้เดินทางจริง")
    doc.add_heading("ผลของการแข่งขันต่อจำนวนครั้งชาร์จ", 2)
    if point["status"] == "eligible" and abs(point["gross"] - point["penalty"] - point["net"]) < .11:
        doc.add_paragraph(f"แบบจำลองประเมินความต้องการในพื้นที่ {_number(point['gross'])} ครั้งต่อวัน "
                          f"เมื่อหักผลจากการแข่งขันประมาณ {_number(point['penalty'])} ครั้งต่อวัน เหลือโอกาสให้บริการสุทธิ {_number(point['net'])} ครั้งต่อวัน")
    if stations and stations[0]["distance"] < 1:
        doc.add_paragraph("มีสถานีในระยะไม่ถึง 1 กม. ควรแสดงราคาต่อหน่วยและสถานะหัวชาร์จว่างในแอป พร้อมระบุทางเข้าให้ชัดเจนสำหรับรถที่มาจากแต่ละฝั่งถนน")
    else:
        doc.add_paragraph("ควรแสดงเวลาเปิดบริการ ราคา และจำนวนหัวชาร์จว่างในแอป เพื่อให้ผู้เดินทางวางแผนแวะชาร์จได้ล่วงหน้า")
    gap = float(plan.demand) - point["net"]
    if gap > 0.005:
        doc.add_paragraph(f"เป้าหมายปีแรกสูงกว่าค่าประเมินของทำเลประมาณ {_number(gap)} ครั้งต่อวัน ควรติดตามยอดชาร์จเฉลี่ยรายสัปดาห์และประเมินผลของกิจกรรมส่งเสริมการขายเทียบกับเป้าหมายนี้")


def _design(doc, plan, forecast):
    _page(doc, "รูปแบบสถานีและงบลงทุน")
    _font(doc.add_paragraph().add_run(
        f"กำลังติดตั้งรวม {forecast['power']:,} kW สำหรับ {forecast['bays']} ช่องจอด"), 15, TEAL, True)
    equipment = forecast["illustration"]
    desc = (f"ตู้ชาร์จ DC {plan.kw} kW จำนวน {plan.cabinets} ตู้ ตู้ละ {plan.bays_per_unit} ช่องจอด "
            f"และตู้ดับเพลิง {equipment['fire_cabinets']} ตู้")
    _station_photo(doc)
    doc.add_paragraph(desc)
    if equipment["reported_transformer"]:
        doc.add_paragraph(equipment["reported_transformer"], "Caption")
    doc.add_heading("สมมติฐานที่ใช้คำนวณรายได้และค่าใช้จ่าย", 2)
    _table(doc, [5.3, 3.3, 5.4, 3.3], [
        ["การใช้บริการ", "ประมาณการ", "ราคาและต้นทุน", "ประมาณการ"],
        ["เป้าปีแรก (คัน/วัน)", _number(plan.demand), "ค่าชาร์จ (บาท/kWh)", f"{plan.price:.2f}"],
        ["พลังงานต่อครั้ง (kWh)", _number(plan.kwh), "ค่าไฟ (บาท/kWh)", f"{plan.cost:.2f}"],
        ["อัตราเติบโตต่อปี", f"{plan.growth:g}%", "แพลตฟอร์ม (% รายได้)", f"{plan.platform:g}%"],
        ["วันเปิดบริการต่อปี", "365", "ส่วนแบ่งพื้นที่ (บาท/kWh)", f"{plan.gp:.2f}"],
        ["เงินลงทุน (บาท)", _number(plan.capex), "ค่าใช้จ่ายคงที่ (บาท/ปี)", _number(plan.fixed)]
    ], totals=True)
    doc.add_heading("รายได้และต้นทุนต่อการชาร์จหนึ่งครั้ง", 2)
    margin = plan.price * (1 - plan.platform / 100) - plan.cost - plan.gp
    doc.add_paragraph(f"รายได้เฉลี่ย {plan.price * plan.kwh:,.2f} บาทต่อครั้ง หลังหักค่าไฟ ค่าบริการแพลตฟอร์ม และส่วนแบ่งเจ้าของพื้นที่ "
                      f"{'เหลือ' if margin >= 0 else 'ขาดทุน'} {abs(margin * plan.kwh):,.2f} บาทต่อครั้ง ก่อนหักค่าใช้จ่ายคงที่")
    y = forecast["constrained_year"]
    msg = f"ขนาดสถานีรองรับได้ประมาณ {forecast['capacity']:g} คันต่อวัน "
    if plan.limit_capacity:
        msg += f"ประมาณการจำกัดยอดบริการตามขนาดสถานีตั้งแต่ปีที่ {y}" if y else "เพียงพอต่อเป้าหมายตลอดระยะประมาณการ"
    else:
        msg += "ประมาณการสมมติว่ารองรับรถได้ตามเป้าทุกปีโดยไม่มีเงินลงทุนเพิ่ม"
        if y:
            msg += f" ซึ่งเกินกำลังบริการเดิมตั้งแต่ปีที่ {y}"
    doc.add_paragraph(msg)
    doc.add_paragraph("คำนวณกำลังบริการจากการเปิด 24 ชั่วโมง ความพร้อมใช้งาน 95% การใช้กำลังไฟสูงสุด 85% และการให้บริการไม่เกิน 22 คันต่อช่องต่อวัน", "Caption")


def _finance(doc, req, forecast):
    _page(doc, "ประมาณการรายได้และการคืนทุน 10 ปี")
    total = forecast["totals"]
    _font(doc.add_paragraph().add_run(f"รายได้ค่าชาร์จรวมประมาณ {total[3]:,} บาท"), 15, TEAL, True)
    headers = ["ปี", "รถเฉลี่ย\nคัน/วัน", "พลังงาน\nkWh/ปี", "รายได้ค่าชาร์จ\nบาท/ปี", "ส่วนเหลือ\nบาท/ปี", "สะสมหลังลงทุน\nบาท"]
    _table(doc, [1.1, 2.25, 3, 3.55, 3.5, 3.9], [headers, *forecast["rows"], total], 1, True)
    doc.add_paragraph("ส่วนเหลือรายปีหักค่าไฟ ค่าบริการแพลตฟอร์ม ส่วนแบ่งเจ้าของพื้นที่ และค่าใช้จ่ายคงที่แล้ว ยอดสะสมหักเงินลงทุนเริ่มต้นครั้งเดียว ตัวเลขทั้งหมดเป็นประมาณการก่อนภาษีและต้นทุนทางการเงิน ยอดรวมคำนวณก่อนปัดเศษ", "Caption")
    doc.add_heading("ผลตอบแทนตามสมมติฐานโครงการ", 2)
    if forecast["payback_year"]:
        doc.add_paragraph(f"คาดว่าจะคืนทุนใน{forecast['payback']} และเหลือเงินสะสมหลังหักเงินลงทุน {total[-1]:,} บาทเมื่อครบ 10 ปี")
    else:
        doc.add_paragraph(f"โครงการยังไม่คืนทุนใน 10 ปี โดยมียอดสะสมต่ำกว่าเงินลงทุน {abs(total[-1]):,} บาท ควรทบทวนงบลงทุนและต้นทุนต่อหน่วยก่อนตัดสินใจ")
    doc.add_paragraph("ระยะคืนทุนคิดจากส่วนเหลือสะสมเทียบกับเงินลงทุน โดยเฉลี่ยส่วนเหลือเป็นรายเดือนในปีที่คืนทุน", "Caption")
    doc.add_heading("ขั้นตอนถัดไป", 2)
    action = "สำรวจจุดเชื่อมต่อไฟฟ้าและแนวเดินสายร่วมกับเจ้าของพื้นที่ เพื่อยืนยันผังช่องจอดและขอบเขตงานตามใบเสนอราคา"
    if forecast["constrained_year"]:
        action += " พร้อมเตรียมพื้นที่สำหรับเพิ่มกำลังบริการเมื่อจำนวนรถสูงขึ้น"
    doc.add_paragraph(action)
    if req.contact:
        _font(doc.add_paragraph().add_run("ผู้ประสานงาน  " + req.contact), 11, TEAL, True)


def build_report(req, point, forecast, snapshot, date):
    plan = req.plan
    site = req.site or "โครงการสถานีชาร์จ จังหวัด" + point["thai"]
    doc = _document(req, site, date)
    spec = f"สถานีชาร์จ DC {plan.kw} kW × {plan.cabinets} ตู้ กำลังรวม {forecast['power']:,} kW รองรับ {forecast['bays']} ช่องจอด"
    _overview(doc, req, point, forecast, snapshot, site, spec)
    _location(doc, point, plan)
    _design(doc, plan, forecast)
    _finance(doc, req, forecast)
    stream = BytesIO()
    doc.save(stream)
    return stream.getvalue()
