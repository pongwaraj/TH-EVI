"""Owner-facing discussion copy, using the same selected map as Area Analysis."""

import json
from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

from . import analyst_data, analyst_auth
from fastapi import Depends, APIRouter, HTTPException, Response

from .area_maps import heat_page
from .area_pdf import DATA, GREY, HERE, MINT, NAVY, TEAL, WHITE, Pin, Report
from .owner_proposal import HeatmapSnapshot
from .station_illustration import Layout, station_png

router = APIRouter()


class OwnerPin(Pin):
    heatmap: HeatmapSnapshot


class OwnerReport(Report):
    heading = "TH-EVI    /    OWNER ANALYSIS"
    footer_text = "TCE    /    ข้อเสนอเบื้องต้นสำหรับเจ้าของพื้นที่"

    def render(self):
        p = self.pin
        plan = self.proposal
        self.set_title(f"TH-EVI | {self.name} | Owner Analysis")
        self.add_page()
        self.box(0, 0, 210, 297, NAVY)
        self.box(17, 15, 32, 21, WHITE)
        self.image(HERE / "static/tce-logo.png", 20, 17, 26)
        self.label(86, 21, "TH-EVI   /   OWNER ANALYSIS", 11, MINT, True, 107, "R")
        self.label(17, 50, "ข้อเสนอสำหรับเจ้าของพื้นที่", 18, MINT, True)
        self.label(17, 65, self.name, 40, WHITE, True)
        self.label(17, 91, f"สถานีชาร์จรถยนต์ไฟฟ้า   •   {self.region}", 17, WHITE)
        self.box(0, 115, 210, 109, WHITE)
        self.image(self.art(), 6, 117, 198, 104, keep_aspect_ratio=True)
        self.label(17, 231, plan.description, 15, WHITE, True)
        self.label(
            17, 248, "ภาพจำลองสำหรับหารือ • ขนาดและตำแหน่งติดตั้งขึ้นกับผลสำรวจหน้างาน", 11, MINT
        )
        self.label(17, 261, self.coords, 10, WHITE)
        self.start("SITE OPPORTUNITY", "พื้นที่จอดรถกับการใช้บริการร้านค้า")
        self.box(17, 62, 176, 46, NAVY)
        self.label(22, 67, "ระหว่างรอชาร์จ ลูกค้าเดินไปที่ไหนได้บ้าง", 19, MINT, True, 164)
        self.label(
            22,
            87,
            "เลือกจุดจอดที่เห็นทางเข้า เดินถึงร้านค้าได้สะดวก และไม่กีดขวางรถที่ผ่าน",
            12,
            WHITE,
            False,
            164,
        )
        if self.meta:
            sample = json.loads(
                (DATA / "meta_mall_operations_20261217.json").read_text()
            )["holdout"]
            self.label(
                17,
                117,
                f"{sample['orders']:,} ครั้งใน 14 วัน   /   เฉลี่ย {sample['orders'] / sample['days']:.1f} ครั้งต่อวัน",
                18,
                TEAL,
                True,
            )
            self.paragraph(
                132,
                "ข้อมูล ChargeX ของสถานีเดิมที่ Meta Mall ระหว่าง 4–17 ธ.ค. 2569 นับจำนวนครั้งชาร์จรวมการใช้ซ้ำ จึงยังสรุปจำนวนลูกค้าใหม่หรือยอดขายเพิ่มของร้านค้าไม่ได้",
            )
        else:
            self.paragraph(
                119,
                "ควรนับรถเข้าออกและเวลาจอดในช่วงเปิดร้าน ทั้งวันทำงานและวันหยุด เพื่อเลือกตำแหน่งที่ผู้ขับขี่เห็นได้ชัดและประเมินผลต่อช่องจอดเดิม",
            )
        self.table(
            164,
            [86, 90],
            ["บริบทรอบพื้นที่", "ข้อมูลในรัศมี 3 กม."],
            [
                ("สถานที่อ้างอิง", f"{len(self.pois)} แห่ง"),
                ("สถานี DC ที่เข้าเกณฑ์", f"{len(self.dc)} แห่ง"),
                ("ระยะทาง", "วัดเส้นตรงจากหมุดที่เลือก"),
            ],
        )
        self.note(
            "วัดประโยชน์ที่ร้านค้าได้รับ",
            "ทดลองคูปองเฉพาะผู้ใช้สถานี แล้วติดตามจำนวนการใช้สิทธิ์และยอดซื้อต่อใบเสร็จ",
            "เปรียบเทียบกับช่วงเวลาเดียวกันก่อนเริ่มกิจกรรม เพื่อประเมินผลต่อร้านค้า",
        )
        heat_page(self)
        self.start("SITE CONCEPT", "รูปแบบสถานีที่เสนอให้สำรวจ")
        self.image(self.art(), 18, 58, 174, 86, keep_aspect_ratio=True)
        self.label(
            17, 146, "ภาพประกอบแนวคิด • ตำแหน่งหม้อแปลงและแนวสายไฟรอผลสำรวจ", 10, GREY
        )
        self.table(
            158,
            [65, 111],
            ["องค์ประกอบ", "แนวทางเบื้องต้น"],
            [
                ("เครื่องชาร์จ", plan.description),
                ("พื้นที่จอด", f"{plan.bays} ช่อง พร้อมทางเดินและพื้นที่เข้าซ่อม"),
                ("การจัดรถ", "ตรวจพื้นที่รอคิวและทางกลับรถช่วงเร่งด่วน"),
                ("ระบบไฟ", "ตรวจโหลดเดิม แนวสาย และจุดเชื่อมต่อ"),
            ],
            12,
        )
        self.note(
            "ข้อพิจารณาก่อนกันพื้นที่",
            "แบบนี้รองรับยอดฐานตามสมมติฐาน โปรดตรวจเวลาจอดจริงและกำลังไฟหน้างาน"
            if plan.ready
            else "ยังต้องยืนยันความต้องการและขนาดสถานีก่อนตกลงจำนวนช่องจอด",
            "หากมีรถรอคิวมาก ให้พิจารณาจุดพักรถหรือขยายช่องจอดในระยะถัดไป",
        )
        self.income()
        self.start("NEXT STEPS", "ข้อเสนอเพื่อเริ่มสำรวจร่วมกัน")
        self.box(17, 62, 176, 43, NAVY)
        self.label(
            22,
            68,
            f"พิจารณาพื้นที่จอด {plan.bays} ช่องและนัดสำรวจ"
            if plan.ready
            else "นัดสำรวจเพื่อยืนยันจำนวนช่องจอด",
            19,
            MINT,
            True,
            164,
        )
        self.label(
            22,
            86,
            "ผลสำรวจจะใช้กำหนดตำแหน่งติดตั้ง งบประมาณ และเงื่อนไขผลตอบแทน",
            12,
            WHITE,
            False,
            164,
        )
        for i, (title, line) in enumerate(
            [
                ("เจ้าของพื้นที่เตรียมข้อมูล", "แผนผังลานจอด เวลาเปิดบริการ และผู้ประสานงานด้านไฟฟ้า"),
                (
                    "ทีม TCE และเจ้าของพื้นที่เดินสำรวจ",
                    "ตรวจทางเข้าออก ระยะเดินไปยังร้านค้า จุดติดตั้งตู้ และระบบไฟที่รองรับ",
                ),
                (
                    "ร่วมกันพิจารณาข้อเสนอเชิงพาณิชย์",
                    "ตกลงผู้ลงทุน ค่าไฟ ค่าดูแล ระยะสัญญา รอบชำระ และการคืนพื้นที่",
                ),
            ]
        ):
            y = 116 + i * 34
            self.box(17, y, 12, 12, TEAL)
            self.label(17, y + 3, str(i + 1), 12, WHITE, True, 12, "C")
            self.label(34, y, title, 15, NAVY, True, 157)
            self.label(34, y + 12, line, 12, GREY, False, 157)
        self.note(
            "เปิดจุดนัดสำรวจใน Google Maps  ↗",
            f"{self.name}    /    {self.coords}",
            "เอกสารเพื่อหารือ • เงื่อนไขการลงทุนและผลตอบแทนขึ้นกับข้อตกลงเป็นลายลักษณ์อักษร",
        )
        self.link(
            17,
            231,
            176,
            38,
            f"https://www.google.com/maps/search/?api=1&query={p.lat},{p.lon}",
        )
        return bytes(self.output())

    def art(self):
        return BytesIO(
            station_png(
                Layout(
                    self.proposal.cabinets,
                    self.proposal.bays // self.proposal.cabinets,
                    "ground",
                )
            )
        )

    def income(self):
        p = self.pin
        self.start("OWNER INCOME", "ทางเลือกรายรับของเจ้าของพื้นที่")
        self.label(
            17,
            60,
            f"กรณีที่ใช้คำนวณโครงการ • {self.proposal.terms} • อัตราตัวอย่าง",
            12,
            TEAL,
            True,
        )
        for i, (title, amount, unit) in enumerate(
            [
                (
                    "ค่าเช่าคงที่",
                    f"{p.rent * self.proposal.bays:,.2f} บาท/เดือน",
                    f"{p.rent:,.2f} บาท/ช่อง × {self.proposal.bays} ช่อง",
                ),
                ("ส่วนแบ่งตามพลังงาน", f"{p.share:,.4f} บาท/kWh", "อ้างอิงหน่วยไฟฟ้าที่จ่ายให้รถ"),
            ]
        ):
            x = 17 + 90 * i
            self.box(x, 74, 86, 46, NAVY if i == 0 else TEAL)
            self.label(x + 4, 79, title, 13, WHITE, True, 78)
            self.label(x + 4, 90, amount, 17, WHITE, True, 78)
            self.label(x + 4, 105, unit, 11, WHITE, False, 78)
        self.label(
            17, 130, "ตัวอย่างรายรับต่อเดือน ก่อนภาษีและค่าใช้จ่ายของเจ้าของพื้นที่", 13, NAVY, True
        )
        self.proposal.income_table(self, 143)
        self.paragraph(198, self.proposal.basis)
        if p.share > 0 and p.rent > 0:
            line = f"ทั้งสองทางเลือกให้รายรับเท่ากันที่ {self.proposal.bays * p.rent / p.share:,.2f} kWh ต่อเดือน"
        else:
            line = "กรุณาตกลงค่าเช่าและส่วนแบ่งต่อหน่วยก่อนเปรียบเทียบ"
        self.note(
            "เจ้าของพื้นที่ควรพิจารณาอะไร",
            line,
            "ค่าเช่าช่วยวางแผนรายรับ ส่วนแบ่งขึ้นกับยอดใช้จริงและต้องมีวิธีตรวจสอบหน่วยไฟ",
        )


@router.post("/api/owner-analysis.pdf")
def download_owner(pin: OwnerPin, user=Depends(analyst_auth.reports)):
    if not pin.province.strip() or pin.heatmap.year != pin.year:
        raise HTTPException(422, "ข้อมูลพื้นที่ไม่ตรงกับแผนที่")
    report = OwnerReport(pin)
    pdf = report.render()
    analyst_data.record(user, pin, "owner", pdf, report)
    return Response(
        pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": "attachment; filename=TH-EVI-Owner-Analysis.pdf",
            "Cache-Control": "no-store",
        },
    )


@router.post("/api/analysis-pair.zip")
def pair(pin: OwnerPin, user=Depends(analyst_auth.reports)):
    if not pin.competition_map or pin.year != pin.heatmap.year:
        raise HTTPException(422, "ข้อมูลแผนที่ไม่ครบ")
    from .spatial import _slug_for_province

    if not _slug_for_province(pin.province):
        raise HTTPException(422, "ไม่พบจังหวัดที่เลือก")
    try:
        area = Report(pin)
        owner = OwnerReport(pin)
        owner.proposal = area.proposal
        output = BytesIO()
        with ZipFile(output, "w", ZIP_DEFLATED) as archive:
            archive.writestr("Area-Analysis-INTERNAL.pdf", area.render())
            archive.writestr("Owner-Analysis.pdf", owner.render())
    except ValueError as error:
        raise HTTPException(422, "ข้อมูลพื้นที่ไม่เพียงพอ") from error
    analyst_data.record(user, pin, "pair", output.getvalue(), area)
    return Response(
        output.getvalue(),
        media_type="application/zip",
        headers={
            "Cache-Control": "no-store",
            "Content-Disposition": "attachment; filename=TH-EVI-Reports.zip",
        },
    )
