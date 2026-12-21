"""Two-page owner investment proposal. Both exports use the same projection."""
import base64
from decimal import Decimal as D, ROUND_HALF_UP
from io import BytesIO
from pathlib import Path

from docx import Document
from docx.shared import Mm, Pt, RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from PIL import Image, ImageOps
from pydantic import BaseModel, ConfigDict, Field, field_validator

ROOT = Path(__file__).parent
NAVY, TEAL, GREY = "143355", "006D63", "476377"


class Plan(BaseModel):
    @field_validator("name", "location", "address", "rationale")
    @classmethod
    def normalize(cls, text):
        return " ".join(text.split())

    model_config = ConfigDict(str_strip_whitespace=True, allow_inf_nan=False, extra="forbid")
    name: str = Field(min_length=1, max_length=48)
    address: str = Field(min_length=1, max_length=85)
    location: str = Field(min_length=1, max_length=175)
    rationale: str = Field(min_length=1, max_length=145)
    kw: int = Field(ge=1, le=1000)
    cabinets: int = Field(ge=1, le=99)
    bays: int = Field(ge=1, le=200)
    investment: D = Field(gt=0, le=1_000_000_000, decimal_places=2)
    cars: D = Field(gt=0, le=1000, decimal_places=2)
    growth: D = Field(ge=0, le=50, decimal_places=2)
    energy: D = Field(gt=0, le=300, decimal_places=2)
    price: D = Field(gt=0, le=100, decimal_places=2)
    cost: D = Field(ge=0, le=100, decimal_places=2)
    fee: D = Field(ge=0, le=100, decimal_places=2)
    upkeep: D = Field(ge=0, le=100000000, decimal_places=2)
    rent: D = Field(ge=0, le=100000000, decimal_places=2)
    days: int = Field(ge=1, le=366)
    hours: int = Field(ge=1, le=24)
    minutes: int = Field(ge=1, le=1440)
    photo: str = Field(max_length=2300000)
    heatmap: str = Field(max_length=1500000)
    layer: str = Field(pattern="^(net|demand|competition)$")


def projection(p):
    balance = -p.investment
    rows, months = [], None
    for year in range(1, 11):
        cars = p.cars * (1 + p.growth / 100) ** (year - 1)
        units = cars * p.days * p.energy
        revenue = units * p.price
        cash = revenue * (1 - p.fee / 100) - units * p.cost - p.upkeep - p.rent
        if balance < 0 <= balance + cash:
            months = 12 * (year - 1 - balance / cash)
        balance += cash
        rows.append((year, cars, revenue, cash, balance))
    return rows, months


def picture(data, size):
    try:
        with Image.open(BytesIO(base64.b64decode(data, validate=True)), formats=["PNG", "JPEG"]) as im:
            if im.width * im.height > 16000000:
                raise ValueError
            img = ImageOps.pad(ImageOps.exif_transpose(im).convert("RGB"), size, color="white")
            buf = BytesIO()
            img.save(buf, format="JPEG", quality=91)
            return buf.getvalue()
    except (ValueError, OSError, Image.DecompressionBombError) as exc:
        raise ValueError("กรุณาตรวจสอบภาพสถานีและภาพแผนที่อีกครั้ง") from exc


def money(x):
    return f"{x.quantize(D(1), rounding=ROUND_HALF_UP):,}"


def content(p, point, net):
    rows, months = projection(p)
    year_paid = next((r[0] for r in rows if r[4] >= 0), None)
    payoff = "ยังไม่คืนทุนภายใน 10 ปี"
    detail = f"สิ้นปีที่ 10 มียอดสะสมหลังหักเงินลงทุน {money(rows[-1][4])} บาท"
    if year_paid:
        n = int(months.to_integral_value(rounding=ROUND_HALF_UP))
        payoff = "คืนทุนประมาณ " + (f"{n//12} ปี " if n >= 12 else "") + (f"{n%12} เดือน" if n%12 else "" if n else "ไม่ถึง 1 เดือน")
        outstanding = p.investment if year_paid == 1 else -rows[year_paid-2][4]
        detail = (f"ต้นปีที่ {year_paid} เหลือเงินลงทุนอีก {money(outstanding)} บาท "
                  f"กระแสเงินสดสุทธิเฉลี่ยเดือนละ {money(rows[year_paid-1][3]/12)} บาท "
                  f"จึงคืนทุนในเวลาประมาณ {months:.1f} เดือนนับจากเปิดบริการ")
    units = p.cars*p.days*p.energy
    demand = f"เป้าหมายปีแรก {p.cars} คันต่อวัน โดยนับการชาร์จหนึ่งครั้งเป็นหนึ่งคัน "
    if net is not None:
        demand += f"TH-EVI ประเมินความต้องการสุทธิในพื้นที่ปี {point.year+543} ที่ {net:,.1f} ครั้งต่อวัน "
        if net > 0:
            demand += f"เป้าหมายคิดเป็น {p.cars*100/D(str(net)):.1f}% ของฐานนี้ "
    else:
        demand += "พื้นที่นี้มีข้อมูลสำหรับคัดกรองทำเล ตัวเลขรถเข้าชาร์จเป็นเป้าหมายของโครงการ "
    capacity = min(D(p.bays*p.hours*60)/p.minutes, D(p.kw*p.cabinets*p.hours)/p.energy)
    exceed = next((y for y,c,*_ in rows if c > capacity), None)
    if exceed == 1 or p.energy*60 > p.kw*p.minutes:
        raise ValueError("เป้าหมายปีแรกหรือพลังงานต่อคันเกินกำลังตู้และเวลาที่กำหนด กรุณาตรวจสอบอีกครั้ง")
    load = (f"ปีแรกเฉลี่ย {p.cars/p.bays:.1f} คันต่อช่องต่อวัน หากจอดคันละ {p.minutes} นาที "
            f"ปีที่ 10 จะใช้ช่องจอดเฉลี่ย {rows[-1][1]*p.minutes/(60*p.bays):.1f} ชั่วโมงต่อวัน ")
    if exceed:
        load += f"ตั้งแต่ปีที่ {exceed} ยอดตามตารางต้องเพิ่มกำลังรองรับ จึงควรประเมินงบขยายก่อนถึงปีดังกล่าว"
    else:
        load += "ควรติดตามเวลารอในช่วงที่มีรถหนาแน่นก่อนเพิ่มช่องจอด"
    if net is not None:
        over = next((y for y,c,*_ in rows if c > D(str(net))), None)
        if over:
            load += f" เป้าหมายปีที่ {over} สูงกว่าฐานสุทธิปัจจุบัน"
    layer = {"net":"โอกาสสุทธิ","demand":"ความต้องการ","competition":"การแข่งขัน"}[p.layer]
    # Blocks carry text, point size, bold, colour and line height.
    return dict(
        stats=[(f"{p.cars} คัน/วัน","เป้าหมายเฉลี่ยปีแรก"),(f"{p.kw} kW × {p.cabinets} ตู้","เครื่องชาร์จเร็ว DC"),(f"{p.bays} ช่องจอด","ช่องจอดสำหรับรถไฟฟ้า")],
        caption=f"ภาพจำลองการจัดวางเครื่องชาร์จ {p.cabinets} ตู้ และช่องจอด {p.bays} ช่อง",
        credit=f"{layer} • {point.resolution_km:g} กม. • © OpenStreetMap",
        side=[("หมุดสีน้ำเงิน • จุดติดตั้งที่เสนอ",18,True,NAVY,22),
              (f"พิกัด {point.lat:.7f}, {point.lon:.7f}",15,False,GREY,18),
              (p.location,16,False,NAVY,18),
              (f"เงินลงทุนเริ่มต้น {money(p.investment)} บาท",18,True,TEAL,25),
              (f"กำลังพิกัดรวม {p.kw*p.cabinets:,} kW เปิดวันละ {p.hours} ชั่วโมง ปีละ {p.days} วัน",16,False,NAVY,18)],
        payoff=payoff,
        summary=f"กระแสเงินสดสุทธิปีแรก {money(rows[0][3])} บาท ที่เป้าหมาย {p.cars} คันต่อวัน และเติบโตปีละ {p.growth}%",
        first=[("ประมาณการ 10 ปีและระยะคืนทุน",26,True,NAVY,34),
               ("สมมติฐานการใช้บริการปีแรก",19,True,TEAL,25),
               (demand+p.rationale,16,False,NAVY,18),
               ("รายรับและค่าใช้จ่ายปีแรก",19,True,TEAL,25),
               (f"เฉลี่ย {p.energy} หน่วยต่อคัน รวม {money(units)} หน่วยต่อปี ราคาขาย {p.price:.2f} บาทต่อหน่วย รายรับ {money(rows[0][2])} บาท "
                f"ค่าไฟ {p.cost:.2f} บาทต่อหน่วย รวม {money(units*p.cost)} บาท ค่าแพลตฟอร์ม {p.fee}% ของรายรับ ({money(rows[0][2]*p.fee/100)} บาท) "
                f"ค่าดูแล {money(p.upkeep)} บาท และค่าเช่า {money(p.rent)} บาทต่อปี",16,False,NAVY,18),
               (f"ประมาณการจำนวนรถเพิ่มขึ้นปีละ {p.growth}% แบบทบต้น",18,True,TEAL,27)],
        table=[["ปีที่","คัน/วัน","รายรับ (บาท)","เงินสดสุทธิ (บาท)","สะสมหลังลงทุน (บาท)"]]+
              [[str(y),f"{c:.2f}",money(r),money(cf),money(b)] for y,c,r,cf,b in rows],
        paid=year_paid,
        last=[(f"ยอดสะสมเริ่มจากเงินลงทุน {money(p.investment)} บาท คำนวณก่อนปัดเศษ โดยคงราคาและอัตราค่าใช้จ่ายเดิม",13,False,GREY,18),
              (payoff,19,True,TEAL,25),(detail,16,False,NAVY,18),
              ("การบริหารช่องจอดระยะยาว",18,True,TEAL,24),(load,15,False,NAVY,17),
              ("คืนทุนแบบไม่คิดลด ก่อนภาษีและดอกเบี้ย ไม่รวมค่าเปลี่ยนอุปกรณ์ครั้งใหญ่ ค่าไฟส่วนเพิ่มและเงินลงทุนขยายสถานี",13,False,GREY,16)])

WIDTHS = [16, 27, 36, 48, 51]
TITLE = "รายงานวิเคราะห์ทำเล  /  สถานีชาร์จรถยนต์ไฟฟ้า"
LOGO = ROOT / "static/tce-logo.png"


def row_style(i, paid):
    if not i:
        return NAVY, "FFFFFF", True
    if i == paid:
        return "D8F0E9", TEAL, True
    return ("EDF3F7" if i%2 == 0 else "F8FAFC"), NAVY, False


def word(p, v, photo, heat):
    d = Document()
    s = d.sections[0]
    s.page_width, s.page_height = Mm(210), Mm(297)
    s.left_margin = s.right_margin = Mm(16)
    s.top_margin = s.bottom_margin = Mm(10)

    def para(t="", size=16, bold=False, color=NAVY, height=18, align=0, host=d):
        a = host.add_paragraph() if host is d or host.paragraphs[0].runs else host.paragraphs[0]
        f = a.paragraph_format
        f.space_before = f.space_after = Pt(0)
        f.line_spacing = Pt(height)
        a.alignment = align
        r = a.add_run(t)
        r.font.name = "TH SarabunPSK"
        r.font.size, r.bold, r.font.color.rgb = Pt(size), bold, RGBColor.from_string(color)
        pr = r._element.get_or_add_rPr()
        pr.rFonts.set(qn("w:cs"), r.font.name)
        for tag, val in [("szCs", size*2), ("bCs", int(bold))]:
            node = OxmlElement("w:"+tag)
            node.set(qn("w:val"), str(val))
            pr.append(node)
        return a

    def pic(data, width, host=d):
        a = para(host=host, align=1)
        a.paragraph_format.line_spacing = 1.0
        a.add_run().add_picture(BytesIO(data), width=Mm(width))

    def cells(widths, table=None):
        if table is None:
            table = d.add_table(rows=0, cols=len(widths))
        table.autofit = False
        row = table.add_row().cells
        for col, cell, w in zip(table.columns, row, widths):
            col.width = cell.width = Mm(w)
        return row

    def shade(cell, fill):
        node = OxmlElement("w:shd")
        node.set(qn("w:fill"), fill)
        cell._tc.get_or_add_tcPr().append(node)

    def header(title):
        a,b = cells([32,146])
        pic(LOGO.read_bytes(), 22, a)
        para(title,16,True,TEAL,23,2,b)

    header(TITLE)
    para(p.name,26,True,NAVY,31)
    para(p.address,15,False,GREY,19)
    pic(photo,170)
    para(v["caption"],13,False,GREY,18,1)
    for i,(c,(val,label)) in enumerate(zip(cells([60,60,58]), v["stats"])):
        shade(c,"E7F5F0" if not i else "EDF3F7")
        para(val,20,True,TEAL if not i else NAVY,26,1,c)
        para(label,14,True,GREY,18,1,c)
    para("ทำเลและกลุ่มผู้ใช้บริการ",21,True,TEAL,28)
    a,b = cells([72,106])
    pic(heat,67,a)
    para(v["credit"],11,False,GREY,14,1,a)
    for block in v["side"]:
        para(*block,host=b)
    para(v["payoff"],21,True,TEAL,27)
    para(v["summary"])
    para("",1,height=1).paragraph_format.page_break_before = True
    header(p.name+" / ประมาณการโครงการ")
    for block in v["first"]:
        para(*block)
    table = d.add_table(rows=0,cols=5)
    for i,row in enumerate(v["table"]):
        fill,color,bold = row_style(i,v["paid"])
        for j,(c,t) in enumerate(zip(cells(WIDTHS,table),row)):
            shade(c,fill)
            para(t,14,bold,color,20,1 if not i or not j else 2,c)
    for block in v["last"]:
        para(*block)
    out = BytesIO()
    d.save(out)
    return out.getvalue()


def pdf(p, v, photo, heat):
    from fpdf import FPDF
    doc = FPDF(format="A4")
    doc.set_auto_page_break(False)
    for style,weight in [("", "Regular"),("B","Bold")]:
        doc.add_font("Sarabun",style,str(ROOT/"fonts"/f"Sarabun-{weight}.ttf"))
    doc.set_text_shaping(True)

    def line(t,size=16,bold=False,color=NAVY,height=18,x=16,w=178,align="L"):
        doc.set_x(x)
        doc.set_font("Sarabun","B" if bold else "",size*.64)
        doc.set_text_color("#"+color)
        # Keep prices and decimal values intact across line breaks.
        if align == "L":
            lines, current = [], ""
            for part in t.split():
                candidate = (current+" "+part).strip()
                if current and doc.get_string_width(candidate) > w-2.2:
                    lines.append(current)
                    current = part
                else:
                    current = candidate
            t = "\n".join(lines+[current])
        doc.multi_cell(w,height*.34,t,align=align,wrapmode="CHAR",new_x="LMARGIN")

    def header(title):
        doc.add_page()
        doc.image(str(LOGO),16,9,22)
        doc.set_y(11)
        line(title,16,True,TEAL,20,41,153,"R")
        doc.set_y(max(24,doc.y))

    header(TITLE)
    line(p.name,26,True,NAVY,34)
    line(p.address,15,False,GREY,21)
    doc.image(BytesIO(photo),20,doc.y,170)
    doc.set_y(doc.y+96)
    line(v["caption"],13,False,GREY,20,align="C")
    y = doc.y
    for i,(val,label) in enumerate(v["stats"]):
        x = 16+i*178/3
        doc.set_fill_color("#EDF3F7" if i else "#E7F5F0")
        doc.rect(x,y,178/3,17,"F")
        doc.set_y(y+1)
        line(val,20,True,NAVY if i else TEAL,25,x,178/3,"C")
        line(label,14,True,GREY,17,x,178/3,"C")
    doc.set_y(y+18)
    line("ทำเลและกลุ่มผู้ใช้บริการ",21,True,TEAL,30)
    y = doc.y
    doc.image(BytesIO(heat),16,y,67)
    doc.set_y(y+67)
    line(v["credit"],11,False,GREY,15,16,67,"C")
    doc.set_y(y)
    for block in v["side"]:
        line(*block,x=88,w=106)
    doc.set_y(max(doc.y,y+73))
    line(v["payoff"],21,True,TEAL,29)
    line(v["summary"])
    header(p.name+" / ประมาณการโครงการ")
    for block in v["first"]:
        line(*block)
    for i,row in enumerate(v["table"]):
        fill,color,bold = row_style(i,v["paid"])
        doc.set_font("Sarabun","B" if bold else "",9)
        doc.set_fill_color("#"+fill)
        doc.set_text_color("#"+color)
        doc.set_x(16)
        for j,(w,t) in enumerate(zip(WIDTHS,row)):
            doc.cell(w,7.5,t,align="C" if not i or not j else "R",fill=True)
        doc.ln(7.5)
    for block in v["last"]:
        line(*block)
    return bytes(doc.output())


def render(plan, point, net, fmt):
    values = content(plan, point, net)
    photo = picture(plan.photo, (1440,810))
    heat = picture(plan.heatmap, (720,720))
    return (pdf if fmt=="pdf" else word)(plan, values, photo, heat)
