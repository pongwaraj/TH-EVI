"""Four-page staff screening report. No financial assumptions in the output."""
from decimal import ROUND_HALF_UP
from reportlab.graphics.barcode.qr import QrCodeWidget
from .area_pdf import NAVY, TEAL, WHITE, PALE, GREY
from .area_maps import heat_page
from .analyst_word import location_image


def qr(pdf, url):
    code = QrCodeWidget(value=url).qr
    code.make()
    n = code.getModuleCount()
    step = 29 / (n + 8)
    pdf.box(158, 235, 29, 29, WHITE)
    for y in range(n):
        for x in range(n):
            if code.isDark(y, x):
                pdf.box(158+(4+x)*step, 235+(4+y)*step, step+.015, step+.015, NAVY)
    pdf.link(158, 235, 29, 29, url)


def render(pdf):
    pin, plan = pdf.pin, pdf.proposal
    cases = [("ต่ำ", "Low"), ("ฐาน", "Base"), ("สูง", "Best")]
    values, basis, confidence = pdf.brief_values
    automatic = bool(values and plan.demand is None)
    pdf.start("01   /   LOCATION", pdf.name)
    pdf.image(location_image(pdf, pin_only=True), 17, 62, 121, 121)
    for i, (label, en) in enumerate(cases):
        y = 62 + 42*i
        pdf.box(142, y, 51, 37, NAVY if i == 1 else PALE)
        pdf.label(146, y+4, f"กรณี{label}   /   {en}", 12, WHITE if i == 1 else TEAL, True, 44)
        pdf.label(146, y+13, f"{values[i]:,.2f}" if values else "รอข้อมูล", 22,
                  WHITE if i == 1 else NAVY, True, 44)
        pdf.label(146, y+27, "ครั้งชาร์จต่อวัน", 11, WHITE if i == 1 else GREY, False, 44)
    pdf.label(17, 186, "หมุดส้มแสดงจุดสำรวจ   •   © OpenStreetMap contributors", 10, GREY)
    pdf.label(17, 199, pin.site_address or pdf.region, 16, NAVY, True)
    pdf.label(17, 211, basis, 12, TEAL)
    pdf.label(17, 220, "ความเชื่อมั่น "+confidence, 11, NAVY, True)
    pdf.box(17, 231, 176, 37, PALE)
    pdf.label(22, 237, "เปิดตำแหน่งใน Google Maps", 16, TEAL, True, 130)
    pdf.label(22, 251, "แตะหรือสแกน QR เพื่อตรวจทางเข้าและจุดกลับรถ", 12, NAVY, False, 130)
    qr(pdf, f"https://www.google.com/maps/search/?api=1&query={pin.lat},{pin.lon}")
    heat_page(pdf, brief=True)

    pdf.start("03   /   LOCAL CONTEXT", "สถานที่สำคัญและสถานีชาร์จใกล้เคียง")
    pdf.image(location_image(pdf, numbered=True, stations=pdf.nearby_dc[:5]), 17, 62, 99, 99)
    pdf.label(121, 62, "จุดอ้างอิงใน 3 กม.", 14, TEAL, True, 72)
    for i, (km, row) in enumerate(pdf.pois[:4]):
        pdf.label(121, 74+i*15, row["name"], 12, NAVY, True, 72)
        pdf.label(121, 81+i*15, f"{km:.2f} กม.", 10, GREY, False, 72)
    if not pdf.pois:
        pdf.label(121, 75, "ยังไม่มีข้อมูลจุดอ้างอิง", 11, GREY, False, 72)
    pdf.label(121, 137, "สถานี DC ที่เข้าเกณฑ์", 12, TEAL, True, 72)
    pdf.label(121, 147, f"3 กม.   {len(pdf.dc)} แห่ง   /   5 กม.   {len(pdf.rivals)} แห่ง", 12, NAVY, True, 72)
    pdf.label(17, 163, "© OpenStreetMap contributors   •   หมายเลขตรงกับตาราง ระยะเส้นตรงจากหมุด", 10, GREY)
    rows = []
    for i, (km, _, name, info) in enumerate(pdf.nearby_dc[:5], 1):
        rows.append((f"{i}   {name}", f"{km:.2f}", f"{info['max_kw']:g}" if info["max_kw"] else "—", f"{info['guns']:g}" if info["guns"] else "—", "DC"))
    pdf.table(176, [76, 20, 25, 18, 37], ["สถานีใกล้สุดใน 5 กม.", "กม.", "kW สูงสุด", "หัว", "ประเภท"],
              rows or [("ยังไม่มีข้อมูล", "—", "—", "—", "—")], height=12)
    pdf.label(17, 255, "ที่มา TH-EVI   •   แสดงสถานี DC ที่เข้าเกณฑ์สูงสุด 5 แห่ง ขีดแสดงข้อมูลที่ยังขาด", 11, GREY)
    pdf.label(17, 264, "ควรตรวจสอบทางเข้า จำนวนหัวที่พร้อมใช้งาน และเวลาเปิดบริการก่อนสรุปผล", 11, TEAL)

    pdf.start("04   /   CHARGING DEMAND", "ประมาณการจำนวนครั้งชาร์จ")
    pdf.label(17, 65, "จำนวนครั้งชาร์จต่อวันตามกำลังบริการจำลอง" if automatic else "ความต้องการก่อนจำกัดด้วยขนาดสถานี   /   ครั้งต่อวัน", 14, TEAL, True)
    table = []
    for i, (label, en) in enumerate(cases):
        y = 83 + i*19
        pdf.label(17, y, f"{en}   /   {label}", 13, NAVY, True, 35)
        pdf.box(53, y, 107, 7, PALE)
        if values:
            v = values[i]
            if v:
                pdf.box(53, y, 107*float(v/max(values)), 7, TEAL if i == 1 else NAVY)
            pdf.label(161, y, f"{v:,.2f}", 13, NAVY, True, 32, "R")
            table.append((en, f"{v:,.2f}", f"{(v*30).quantize(1, rounding=ROUND_HALF_UP):,}", f"{v*pin.session_kwh:,.1f}"))
        else:
            pdf.label(161, y, "รอข้อมูล", 12, GREY, False, 32, "R")
            table.append((en, "—", "—", "—"))
    pdf.table(142, [40, 44, 46, 46], ["กรณี", "ครั้ง / วัน", "ครั้ง / 30 วัน", "kWh / วัน"], table)
    pdf.label(17, 201, basis if values else "ยังไม่มีค่าฐาน • สำรวจจำนวนรถและพฤติกรรมการจอดก่อนประเมิน", 12, TEAL, True)
    if values:
        pdf.label(17, 211, "ต่ำ 75% • สูง 125% ของฐาน ไม่เกินกำลังบริการจำลอง" if automatic else plan.basis.splitlines()[1].split(" • จำกัด")[0], 11, GREY)
    pdf.label(17, 220, pin.demand_note or "จำนวนครั้งชาร์จอาจรวมรถคันเดิมหลายครั้ง", 11, GREY)
    pdf.note("ความเชื่อมั่น "+confidence, "ใช้คัดกรองเบื้องต้น ควรนับรถหน้าทำเลและตรวจสอบการเข้าถึงก่อนตัดสินใจ",
             "ตรวจสอบสมมติฐานก่อนนำไปใช้ • กรณีต่ำและสูงเป็นกรอบวางแผน ไม่ใช่ช่วงความเชื่อมั่น")
    return bytes(pdf.output())
