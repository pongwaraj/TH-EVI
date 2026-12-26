"""Screening scenarios for new DC configurations at a selected location."""

from decimal import Decimal as D

from .data import load_evhub_sinexcel_prices
from .executive import Plan, project_with_volume

PACKAGES = ("INT-XS-1-30", "INT-S-2-60", "INT-S-2-120", "INT-S-2-180", "INT-M-4-120")
CASES = (("Conservative", D("0.75")), ("Base", D(1)), ("Upside", D("1.25")))


def compare(pin, reference=None):
    observed = pin.visits is None and reference is not None
    demand = D(str(reference)) if observed else pin.visits
    prices = load_evhub_sinexcel_prices().set_index("package_code")
    cases = []
    targets = (pin.visits_low, demand, pin.visits_best)
    for (name, factor), override in zip(CASES, targets):
        daily = override if override is not None else round((demand or D(0)) * factor, 2)
        rows = []
        for code in PACKAGES:
            item = prices.loc[code]
            power = int(item.charger_power_kw)
            capex = int(item.customer_capex_thb)
            bays = int(item.parking_stalls)
            cabinets = 2 if code == "INT-M-4-120" else 1
            plan = Plan(
                demand=daily,
                cabinets=cabinets,
                kw=power,
                bays_per_unit=bays // cabinets,
                capex=capex,
                growth=0,
                price=pin.sale,
                cost=pin.energy_cost,
                fixed=pin.annual_cost
                + (pin.rent * bays * 12 if pin.payment == "rent" else 0),
                platform=pin.fee,
                gp=pin.share if pin.payment == "share" else 0,
                kwh=pin.session_kwh,
            )
            result, (sessions, energy) = project_with_volume(plan)
            margin = plan.price * (1 - plan.platform / 100) - plan.cost - plan.gp
            threshold = (
                (plan.capex / 5 + plan.fixed) / (365 * plan.kwh * margin)
                if margin > 0
                else None
            )
            first = result["rows"][0]
            net = result["rows"][4][-1]
            rows.append(
                {
                    "power": power,
                    "cabinets": cabinets,
                    "sessions": sessions,
                    "energy": energy,
                    "label": f"{cabinets}×{power}" if cabinets > 1 else str(power),
                    "bays": bays,
                    "capex": capex,
                    "capacity": result["capacity"],
                    "threshold": threshold,
                    "served": first[1],
                    "revenue": first[3],
                    "cash": first[4],
                    "net": net,
                    "roi": 100 * net / capex,
                    "months": result["months"],
                    "limited": result["constrained_year"] is not None,
                }
            )
        cases.append((name, plan.demand, rows))
    return Proposal(pin, demand, observed, cases)


class Proposal:
    def __init__(self, pin, demand, observed, cases):
        self.demand, self.observed, self.cases = demand, observed, cases
        base = cases[1][2]
        feasible = [r for r in base if not r["limited"]]
        selected = (
            max(feasible, key=lambda r: r["net"])
            if feasible
            else max(base, key=lambda r: r["capacity"])
        )
        if demand is None or demand == 0:
            selected = base[0]
        self.rows = [(name, rows[base.index(selected)]) for name, _, rows in cases]
        self.bays = selected["bays"]
        self.cabinets = selected["cabinets"]
        self.power = selected["power"]
        self.description = f"DC {self.power} kW × {self.cabinets} ตู้ • รวม {self.power * self.cabinets} kW • {self.bays} ช่องจอด"
        self.ready = bool(demand and feasible and selected["net"] > 0)
        if not self.ready:
            self.description = "ตัวอย่างเพื่อสำรวจ • " + self.description
        self.reason = (
            decision(base)[1]
            if demand is not None
            else "ยังขาดยอดฐาน ใช้ขนาดเล็กสุดเพื่อสำรวจพื้นที่เท่านั้น"
        )
        if not feasible:
            self.reason = "ขนาดสูงสุดยังรองรับยอดฐานไม่ครบ ต้องออกแบบเพิ่มก่อนเสนอราคา"
        self.conclusion = ("เก็บข้อมูลการใช้งานก่อนเลือกขนาดสถานี" if demand is None
                           else decision(base)[0])
        self.terms = (
            f"ค่าเช่า {pin.rent:,.2f} บาท/ช่อง/เดือน"
            if pin.payment == "rent"
            else f"ส่วนแบ่ง {pin.share} บาท/kWh"
        )
        if demand is None:
            self.basis = "รอยืนยันจำนวนครั้งชาร์จต่อวัน จึงยังไม่ประมาณรายรับตามหน่วยไฟ"
        else:
            source = "ข้อมูลสถานีเดิม 4–17 ธ.ค. 2569" if observed else "สมมติฐานผู้วิเคราะห์"
            low = "75% ของฐาน" if pin.visits_low is None else "กำหนดเอง"
            best = "125% ของฐาน" if pin.visits_best is None else "กำหนดเอง"
            self.basis = f"ฐาน {demand:.2f} ครั้ง/วัน ({source}) • {pin.session_kwh} kWh/ครั้ง\nLow {low} • Best {best} • จำกัดตามกำลังบริการ คิด 365 วัน ÷ 12 เดือน"
        self.confidence = ("ปานกลาง • อิงยอดเดิมเพียง 14 วัน" if observed
                           else "ไม่ได้ประเมิน • ผู้วิเคราะห์กำหนดฐานเอง")
        self.rent = pin.rent * self.bays
        self.rate = pin.share

    def income_table(self, pdf, y):
        rows = []
        for name, r in self.rows:
            kwh = r["energy"] / 12
            rows.append(
                (
                    name,
                    f"{r['sessions']:.2f}" if self.demand is not None else "—",
                    f"{kwh:,.2f}" if self.demand is not None else "—",
                    f"{self.rent:,.2f}",
                    f"{kwh * self.rate:,.2f}" if self.demand is not None else "—",
                )
            )
        pdf.table(
            y,
            [39, 27, 35, 36, 39],
            ["กรณี", "ครั้ง/วัน", "kWh/เดือน", "ค่าเช่า/เดือน", "ส่วนแบ่ง/เดือน"],
            rows,
            12,
        )


def decision(rows):
    feasible = [r for r in rows if not r["limited"]]
    if not feasible:
        return (
            "ความต้องการสูงกว่าเพดานทุกขนาด",
            "เปรียบเทียบแบบหลายตู้และเพิ่มช่องจอดก่อนเลือกกำลังไฟ",
        )
    best = max(feasible, key=lambda r: r["net"])
    if best["net"] <= 0:
        return "ชะลอการลงทุน", "ไม่มีตัวเลือกที่รองรับยอดฐานได้ครบและมีเงินเหลือหลังหักทุนใน 5 ปี"
    return (
        f"ตรวจราคาและระบบไฟสำหรับ {best['label']} kW",
        "ตัวเลือกนี้รองรับยอดฐานและให้เงินเหลือสะสม 5 ปีสูงสุดในกลุ่มที่รองรับได้ครบ",
    )


def add_brief(pdf, cell):
    pin = pdf.pin
    demand, observed, cases = (
        pdf.proposal.demand,
        pdf.proposal.observed,
        pdf.proposal.cases,
    )
    base = cases[1][2]
    pdf.start("EXECUTIVE BRIEF", "ศักยภาพทำเลและข้อเสนอผู้บริหาร")
    supported = [r for r in pdf.cells if r["demand_score"] > 0]
    score = cell["demand_score"]
    rank = (
        100 * sum(r["demand_score"] < score for r in supported) / len(supported)
        if supported
        else None
    )
    pdf.box(17, 62, 176, 40, (12, 37, 60))
    for i, (value, label) in enumerate(
        [
            (f"{rank:.0f}%" if rank is not None else "—", "ช่องที่คะแนนต่ำกว่า"),
            (len(pdf.dc), "คู่แข่ง DC ใน 3 กม."),
            (f"{demand:.1f}" if demand is not None else "รอข้อมูล", "ยอดฐาน ครั้ง/วัน"),
        ]
    ):
        pdf.label(21 + i * 57, 66, value, 22, (92, 227, 198), True, 52)
        pdf.label(21 + i * 57, 83, label, 11, (255, 255, 255), False, 53)
    pdf.paragraph(
        110,
        f"คะแนนความต้องการของช่องที่เลือกเทียบกับ {len(supported)} ช่องที่มีคะแนนบวกในกรอบวิเคราะห์ 8.8 × 7.3 กม. กริด {pdf.resolution:g} กม. ตัวเลขนี้ใช้จัดลำดับสำรวจ ไม่ใช่โอกาสสำเร็จของโครงการ",
    )
    if demand is not None:
        title, reason = decision(base)
        pdf.label(17, 142, title, 18, bold=True)
        pdf.paragraph(156, reason)
        pdf.table(
            176,
            [42, 37, 97],
            ["สถานการณ์", "ต้องการ/วัน", "รองรับได้ครบ"],
            [
                (
                    name,
                    f"{target:.2f}",
                    ", ".join(str(r["label"]) for r in rows if not r["limited"]) + " kW"
                    if any(not r["limited"] for r in rows)
                    else "ต้องเพิ่มช่องจอด",
                )
                for name, target, rows in cases
            ],
            11,
        )
    else:
        pdf.label(17, 146, "สำรวจความต้องการก่อนตัดสินใจลงทุน", 17, bold=True)
        pdf.paragraph(
            162,
            "ใช้เกณฑ์จำนวนครั้งต่อวันที่ต้องทำได้ในหน้าถัดไป ตรวจจำนวนรถเข้าออก ระยะเวลาจอด และกำลังไฟที่ขอได้ แล้วกรอกยอดฐานในแอปเพื่อจำลองทั้งสามสถานการณ์",
        )
    pdf.note(
        "ที่มาของยอดฐาน",
        "เฉลี่ยจากการชาร์จจริงที่ Meta Mall วันที่ 4–17 ธ.ค. 2569 บนสถานีเดิม 6 หัว"
        if observed
        else (
            pdf.proposal.basis.splitlines()[0]
            if demand is not None
            else "ยังไม่มีข้อมูลยืนยันจำนวนครั้งชาร์จของทำเลนี้"
        ),
        "จำลองการติดตั้งใหม่ • ยืนยันยอดเข้าถึง ค่าไฟ และต้นทุนหน้างานก่อนอนุมัติ",
    )
    pdf.start("CAPACITY", "เปรียบเทียบขนาดสถานี")
    pdf.table(
        65,
        [32, 26, 45, 35, 38],
        ["ตู้ kW", "ช่อง", "ลงทุน บาท", "สูงสุด/วัน", "คืนทุน 5 ปี¹"],
        [
            (
                r["label"],
                r["bays"],
                f"{r['capex']:,}",
                f"{r['capacity']:.1f}",
                f"{r['threshold']:.2f}" if r["threshold"] is not None else "ทำไม่ได้",
            )
            for r in base
        ],
        11,
    )
    pdf.paragraph(
        134,
        "¹ จำนวนครั้งต่อวันเฉลี่ยที่ต้องให้บริการเพื่อคืนทุนภายใน 5 ปี หากเกินเพดานของตู้ แผนนี้ทำไม่ได้ภายใต้สมมติฐานปัจจุบัน",
    )
    pdf.label(17, 160, "สมมติฐานคงที่ตลอดโครงการ", 15, bold=True)
    pdf.paragraph(
        172,
        f"ขาย {pin.sale:.2f} บาท/หน่วย • ค่าไฟ {pin.energy_cost:.2f} บาท/หน่วย • แพลตฟอร์ม {pin.fee}%\n{pdf.proposal.terms} • ค่าใช้จ่ายอื่น {pin.annual_cost:,.0f} บาท/ปี\nพลังงาน {pin.session_kwh} kWh/ครั้ง • 24 ชม. • พร้อมใช้ 95% • ใช้กำลังสูงสุด 85%\nจำกัด 22 ครั้ง/ช่อง/วัน • 365 วัน/ปี • ปริมาณคงที่ตลอด 5 ปี",
    )
    pdf.note(
        "เงินลงทุนอ้างอิง EV Hub • SINEXCEL",
        "ใช้ราคาแพ็กเกจลูกค้าในฐาน TH-EVI ต้องขอใบเสนอราคาและตรวจค่าเชื่อมระบบไฟอีกครั้ง",
        "ยังไม่รวมรายการที่ใส่ 0 บาท • ก่อนภาษี ดอกเบี้ย และการคิดลด • ไม่รวมการเปลี่ยนเครื่อง",
    )
    if demand is None:
        return
    pdf.start("RETURN SCENARIOS", "ผลตอบแทนจากการดำเนินงาน 3 กรณี")
    for i, (name, target, rows) in enumerate(cases):
        y = 58 + i * 56
        pdf.label(
            17,
            y,
            f"{name}   /   {['Low', 'Base', 'Best'][i]}   •   {target:.2f} ครั้งต่อวัน",
            12,
            bold=True,
        )
        pdf.table(
            y + 8,
            [25, 23, 34, 34, 31, 29],
            ["kW", "ครั้ง/วัน", "ขาย/ปี", "เหลือ/ปี", "คืนทุน", "ROI 5 ปี"],
            [
                (
                    r["label"],
                    r["served"],
                    f"{r['revenue']:,}",
                    f"{r['cash']:,}",
                    (
                        f"{max(1, r['months'])} เดือน"
                        if r["months"] is not None
                        else ">10 ปี"
                        if r["cash"] > 0
                        else "ไม่คืนทุน"
                    ),
                    f"{r['roi']:.1f}%",
                )
                for r in rows
            ],
            7.8,
        )
    pdf.note(
        "หน่วยบาท • คำนวณจากจำนวนครั้งที่รองรับได้จริงตามแบบจำลอง",
        "เงินเหลือ = ยอดขายหักค่าไฟ ค่าระบบ ส่วนแบ่งพื้นที่ และค่าใช้จ่ายคงที่ที่ระบุ",
        "ROI 5 ปี = (เงินเหลือสะสม 5 ปี − เงินลงทุน) ÷ เงินลงทุน • คืนทุนแบบไม่คิดลด",
    )
