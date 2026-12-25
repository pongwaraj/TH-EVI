"""Investment proposal sharing the Analyst location evidence and A4 design."""
from io import BytesIO
from types import SimpleNamespace

from .analyst_context import PROFILES
from .analyst_investment import investment, whole
from .analyst_word import GREY, NAVY, TEAL, heading, line, maps, nearby_table, picture, table
from .station_illustration import layout_for, station_png


def amount(value):
    return f"{whole(value):,}"


def page(doc, title):
    p = line(doc, title, 24, NAVY, True, 0)
    p.paragraph_format.page_break_before = True


def render(doc, report):
    pin = report.pin
    plan = report.proposal
    data = investment(pin, plan)
    total = data["totals"]
    units, kw, ports, bays = (data[key] for key in ("units", "kw", "ports", "bays"))
    case = pin.invest_case.title()
    kind, audience, action = PROFILES[pin.business]
    if pin.site_address:
        line(doc, pin.site_address, 15, GREY)
    heading(doc, "ข้อเสนอการลงทุนสถานีชาร์จรถยนต์ไฟฟ้า")
    table(doc, [("งบลงทุน", "เครื่องชาร์จ DC", "กำลังติดตั้งรวม", "ช่องจอด"),
                (amount(pin.invest_capex)+" บาท", f"{kw} kW × {units} ตู้",
                 f"{kw*units:,} kW", f"{bays} ช่อง")], (4.8, 4.8, 4.2, 3.4))
    layout = layout_for(SimpleNamespace(cabinets=units, bays_per_unit=ports, mount="auto", kw=kw))
    picture(doc.add_paragraph(), BytesIO(station_png(layout)), 16.5, 8.1)
    line(doc, f"ภาพจำลองการจัดวาง • {ports} ช่องต่อตู้ • ตู้ดับเพลิง {layout.fire_count} ตู้ • ตำแหน่งอุปกรณ์ขึ้นกับผลสำรวจ", 14, GREY)
    heading(doc, f"โอกาสให้บริการในพื้นที่{kind}")
    line(doc, f"กลุ่มเป้าหมายคือ{audience} • {action}", 15)
    if report.pois:
        line(doc, "จุดสนใจใกล้เคียง   " + " • ".join(f"{r['name'][:32]} ({d:.2f} กม.)" for d, r in report.pois[:2]), 15)
    heading(doc, f"ดีมานด์ปีแรก • เลือกกรณี {case}")
    line(doc, "   /   ".join(f"{name} {target:,.2f}" for name, (_, target, _) in
                           zip(("Low", "Base", "Best"), plan.cases)) + " ครั้งต่อวัน", 16, NAVY, True)
    line(doc, f"คาดว่าจะให้บริการ {data['rows'][0]['served']:,.2f} ครั้งต่อวัน เฉลี่ย {pin.session_kwh} kWh ต่อครั้ง "
              f"เติบโต {pin.invest_growth}% ต่อปี", 15)
    line(doc, f"รายได้ปีแรก {amount(data['rows'][0]['revenue'])} บาท • {data['payback']}", 18, TEAL, True)
    if pin.demand_note:
        line(doc, pin.demand_note, 14, GREY)

    page(doc, "ศักยภาพพื้นที่และการแข่งขัน")
    maps(doc, report, numbered=True)
    nearby_table(doc, report)

    page(doc, "ประมาณการรายได้และผลตอบแทน 10 ปี")
    line(doc, f"{case} • ปีแรก {data['first']:,.2f} ครั้งต่อวัน เติบโตทบต้น {pin.invest_growth}% ต่อปี "
              f"เปิด 365 วัน ชาร์จเฉลี่ย {pin.session_kwh} kWh ต่อครั้ง", 15)
    line(doc, f"ขาย {pin.sale:.2f} บาท/kWh • ค่าไฟ {pin.energy_cost:.2f} บาท/kWh • ค่าแพลตฟอร์ม {pin.fee}% ของรายได้", 15)
    land = {"none": "ไม่มีค่าใช้พื้นที่", "rent": f"ค่าเช่า {pin.rent:,.2f} บาทต่อช่องต่อเดือน",
            "share": f"GP {pin.share} บาท/kWh"}[pin.invest_land]
    line(doc, f"{land} • ค่าใช้จ่ายอื่น {pin.annual_cost:,.2f} บาทต่อปี • อัตราคงที่ตลอดโครงการ", 15)
    heading(doc, "ผลดำเนินงานตามกำลังที่รองรับได้ (บาท)")
    rows = [("ปี", "ครั้ง/วัน", "kWh", "รายได้", "ต้นทุนรวม", "กำไรขั้นต้น", "เงินสดสุทธิ¹", "สะสม²")]
    keys = ("energy", "revenue", "cost", "gross", "cash", "balance")
    for row in data["rows"]:
        rows.append((str(row["year"]), f"{row['served']:,.2f}", *(amount(row[k]) for k in keys)))
    rows.append(("รวม", "—", *(amount(total[k]) for k in keys[:-1]), amount(data["rows"][-1]["balance"])))
    table(doc, rows, (1, 1.65, 2.1, 2.4, 2.35, 2.5, 2.55, 2.65), highlight=False, finance=True)
    line(doc, "กำไรขั้นต้นหักค่าไฟและค่าแพลตฟอร์มแล้ว • ต้นทุนรวมครอบคลุมค่าใช้พื้นที่และค่าใช้จ่ายอื่นด้วย", 13, GREY)
    line(doc, "¹ รายได้หักต้นทุนรวม ก่อนภาษีและดอกเบี้ย   ² เงินสดสะสมหลังหักงบลงทุน • คำนวณก่อนปัดเศษ", 13, GREY)
    heading(doc, "ต้นทุนรวม 10 ปีและระยะคืนทุน")
    line(doc, f"ค่าไฟ {amount(total['electricity'])} บาท • ค่าแพลตฟอร์ม {amount(total['platform'])} บาท "
              f"• ค่าใช้พื้นที่ {amount(total['land'])} บาท • ค่าใช้จ่ายอื่น {amount(pin.annual_cost*10)} บาท", 15)
    line(doc, f"{data['payback']} • เงินสดสะสมหลังหักเงินลงทุน ณ สิ้นปีที่ 10 เท่ากับ {amount(data['rows'][-1]['balance'])} บาท", 16, TEAL, True)
    if data["months"]:
        line(doc, f"จุดคืนทุนประมาณเดือนที่ {data['months']} คำนวณจากเงินสดดำเนินงานเฉลี่ยรายเดือนในแต่ละปี โดยไม่คิดลด", 14, GREY)
    else:
        line(doc, "เงินสดจากการดำเนินงานสะสมตลอด 10 ปียังต่ำกว่าเงินลงทุนเริ่มต้น", 14, GREY)
    line(doc, f"รองรับได้ {data['ceiling']:,.1f} ครั้งต่อวัน • เปิด 24 ชม. พร้อมใช้ 95% ใช้กำลังสูงสุด 85% จำกัด 22 ครั้งต่อช่องต่อวัน", 14)
    if data["limited"]:
        line(doc, f"เริ่มเกินกำลังบริการปีที่ {data['limited']} หากขยายให้รองรับเป้าหมายทั้งหมด รายได้ 10 ปีจะอยู่ที่ "
                  f"{amount(data['target_sales'])} บาท และกำไรขั้นต้น {amount(data['target_gross'])} บาท ก่อนพิจารณาเงินลงทุนเพิ่ม", 14, GREY)
