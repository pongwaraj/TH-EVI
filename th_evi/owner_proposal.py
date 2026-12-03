"""Owner lease and energy share proposals using explicit planning assumptions."""

from base64 import b64decode
from binascii import Error as Base64Error
from decimal import Decimal, ROUND_HALF_UP
from io import BytesIO
from typing import Literal

from docx import Document
from docx.shared import Cm, Pt, RGBColor
from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from PIL import Image
from pydantic import BaseModel, ConfigDict, Field


router = APIRouter(prefix="/api/owner-proposals", tags=["owner proposals"])
WORD_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


class OwnerProposalInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)

    site_name: str = Field(min_length=1, max_length=120)
    province: str = Field(min_length=1, max_length=80)
    lat: Decimal = Field(ge=-90, le=90)
    lon: Decimal = Field(ge=-180, le=180)
    bays: int = Field(ge=1, le=100)
    total_kw: Decimal = Field(gt=0, le=10000, decimal_places=2)
    term_years: int = Field(ge=1, le=30)
    rent_per_bay_month: Decimal = Field(ge=0, le=1000000, decimal_places=2)
    rent_increase_pct: Decimal = Field(ge=0, le=100, decimal_places=2)
    rent_interval_years: int = Field(ge=1, le=30)
    gp_per_kwh: Decimal = Field(ge=0, le=100, decimal_places=4)
    first_year_sessions_per_day: Decimal = Field(gt=0, le=10000, decimal_places=2)
    growth_pct: Decimal = Field(ge=0, le=100, decimal_places=2)
    kwh_per_session: Decimal = Field(gt=0, le=500, decimal_places=2)
    days_per_year: int = Field(ge=1, le=365)


class HeatmapSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")

    png_base64: str = Field(min_length=1, max_length=3_800_000)
    layer: Literal["demand", "net"]
    resolution_km: Decimal = Field(gt=0, le=10, allow_inf_nan=False)
    year: int = Field(ge=2000, le=2100)

    def image_stream(self) -> BytesIO:
        try:
            stream = BytesIO(b64decode(self.png_base64, validate=True))
            with Image.open(stream, formats=["PNG"]) as image:
                if not (1 <= image.width <= 1000 and 1 <= image.height <= 700):
                    raise ValueError("Outside permitted dimensions")
                image.verify()
            stream.seek(0)
            return stream
        except (Base64Error, ValueError, OSError, SyntaxError, Image.DecompressionBombError) as exc:
            raise HTTPException(422, "Invalid Heat Map PNG snapshot") from exc


class OwnerProposalDownload(OwnerProposalInput):
    heatmap: HeatmapSnapshot | None = None


def rounded(value, unit="0.01") -> Decimal:
    return value.quantize(Decimal(unit), rounding=ROUND_HALF_UP)


def calculate_proposal(req: OwnerProposalInput) -> dict:
    rows = []
    total_gp = total_rent = Decimal(0)
    for offset in range(req.term_years):
        sessions = req.first_year_sessions_per_day * (1 + req.growth_pct / 100) ** offset
        energy = sessions * req.kwh_per_session * req.days_per_year
        rent_per_bay = req.rent_per_bay_month * (1 + req.rent_increase_pct / 100) ** (offset // req.rent_interval_years)
        monthly_rent = rent_per_bay * req.bays
        annual_rent = monthly_rent * 12
        annual_gp = energy * req.gp_per_kwh
        total_gp += annual_gp
        total_rent += annual_rent
        rows.append({"year": offset + 1, "sessions_per_day": str(rounded(sessions, "0.1")),
                     "annual_kwh": str(rounded(energy, "1")), "annual_gp": str(rounded(annual_gp)),
                     "rent_per_bay_month": str(rounded(rent_per_bay)),
                     "monthly_rent": str(rounded(monthly_rent)), "annual_rent": str(rounded(annual_rent))})
    return {"rows": rows, "total_gp": str(rounded(total_gp)), "total_rent": str(rounded(total_rent)),
            "difference": str(rounded(total_gp - total_rent))}


@router.post("/preview")
def preview_owner_proposal(req: OwnerProposalInput):
    return calculate_proposal(req)


@router.post("/download.docx", response_class=Response)
def download_owner_proposal(req: OwnerProposalDownload):
    result = calculate_proposal(req)
    heatmap_image = req.heatmap.image_stream() if req.heatmap else None
    doc = Document()
    section = doc.sections[0]
    section.page_width, section.page_height = Cm(21), Cm(29.7)
    section.top_margin = section.bottom_margin = Cm(1.5)
    section.left_margin = section.right_margin = Cm(1.9)
    for name, size in [("Normal", 16), ("Title", 25), ("Heading 1", 20)]:
        style = doc.styles[name]
        style.font.name = "TH Sarabun New"
        style.font.size = Pt(size)
        style.font.color.rgb = RGBColor(0, 0, 0)
    for border in doc.styles["Title"].element.xpath("./w:pPr/w:pBdr/w:bottom"):
        border.getparent().remove(border)

    def add_table(headers, rows):
        table = doc.add_table(rows=1, cols=len(headers), style="Light Shading Accent 1")
        for cell, label in zip(table.rows[0].cells, headers):
            cell.text = label
        from docx.oxml import OxmlElement
        table.rows[0]._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
        for row in rows:
            for cell, value in zip(table.add_row().cells, row):
                cell.text = str(value)
        for row in table.rows:
            for cell in row.cells:
                cell.paragraphs[0].paragraph_format.space_after = Pt(0)

    def money(value):
        return f"{Decimal(value):,.2f}"

    doc.add_heading("ข้อเสนอความร่วมมือจัดตั้งสถานีชาร์จรถยนต์ไฟฟ้า", 0)
    doc.add_paragraph(req.site_name)
    doc.add_paragraph("เรียน เจ้าของและผู้บริหารพื้นที่")
    doc.add_paragraph("เสนอโดย บริษัท ทีซีอี โปรเจกต์ จำกัด")
    doc.add_paragraph(f"TCE Project ขอเสนอการลงทุน ติดตั้ง และบริหารสถานีชาร์จรถยนต์ไฟฟ้าขนาด {req.bays} ช่องจอด พร้อมทางเลือกผลตอบแทนสำหรับเจ้าของพื้นที่")
    doc.add_heading("รูปแบบสถานีที่เสนอ", 1)
    add_table(["รายการ", "รายละเอียด"], [
        ("ทำเล", f"{req.province} พิกัด {req.lat:.6f}, {req.lon:.6f}"),
        ("ช่องจอดและกำลังรวม", f"{req.bays} ช่องจอด กำลังรวม {req.total_kw:g} kW"),
        ("ระยะเวลาข้อเสนอ", f"{req.term_years} ปี"),
    ])
    doc.add_heading("ทางเลือกผลตอบแทนเจ้าของพื้นที่", 1)
    first = result["rows"][0]
    add_table(["ทางเลือก", "ปีแรก (บาท)", f"รวม {req.term_years} ปี (บาท)"], [
        (f"ส่วนแบ่ง GP {req.gp_per_kwh:g} บาท/kWh", money(first["annual_gp"]), money(result["total_gp"])),
        (f"ค่าเช่าเริ่มต้น {req.rent_per_bay_month:,f} บาท/ช่อง/เดือน", money(first["annual_rent"]), money(result["total_rent"])),
    ])
    doc.add_paragraph(f"ค่าเช่าปรับ {req.rent_increase_pct:g}% ทุก {req.rent_interval_years} ปีจากอัตรารอบก่อนหน้า ส่วนแบ่ง GP คิดตามพลังงานที่ให้บริการจริง")
    doc.add_paragraph("TCE Project ขอสำรวจร่วมกับเจ้าของพื้นที่เพื่อกำหนดผังช่องจอด ทางเข้าออก ระบบไฟฟ้า และรอบการชำระเงิน")
    doc.add_heading("ตารางเปรียบเทียบผลตอบแทน", 0).paragraph_format.page_break_before = True
    doc.add_paragraph(f"ฐานประมาณการปีแรก {req.first_year_sessions_per_day:g} ครั้งชาร์จต่อวัน เพิ่ม {req.growth_pct:g}% ต่อปี ใช้ {req.kwh_per_session:g} kWh ต่อครั้ง และ {req.days_per_year} วันต่อปี ตามสมมติฐานของข้อเสนอนี้")
    add_table(["ปี", "ครั้ง/วัน", "พลังงาน/ปี (kWh)", "GP/ปี (บาท)", "ค่าเช่า/ปี (บาท)"], [
        (row["year"], row["sessions_per_day"], f'{int(row["annual_kwh"]):,}', money(row["annual_gp"]), money(row["annual_rent"]))
        for row in result["rows"]
    ] + [("รวม", "", "", money(result["total_gp"]), money(result["total_rent"]))])
    doc.add_paragraph("ตัวเลขผลตอบแทนแสดงก่อนภาษีและค่าใช้จ่ายของเจ้าของพื้นที่ ยอดรวมคำนวณก่อนปัดเศษ")
    if req.heatmap:
        doc.add_heading("Heat Map ของทำเลที่เสนอ", 0).paragraph_format.page_break_before = True
        doc.add_paragraph(f"{req.site_name} พิกัด {req.lat:.6f}, {req.lon:.6f}")
        with Image.open(heatmap_image) as image:
            width = min(17.2, 17.0 * image.width / image.height)
        heatmap_image.seek(0)
        doc.add_picture(heatmap_image, width=Cm(width))
        layer_name = {"demand": "Demand", "net": "Net Opportunity"}[req.heatmap.layer]
        doc.add_paragraph(f"TH-EVI Planning ชั้น {layer_name} ปี {req.heatmap.year} เซลล์ {req.heatmap.resolution_km:g} กม. จุดสีน้ำเงินแสดงทำเลที่เสนอ")
    stream = BytesIO()
    doc.save(stream)
    return Response(stream.getvalue(), media_type=WORD_TYPE, headers={
        "Content-Disposition": 'attachment; filename="owner-proposal.docx"',
        "Cache-Control": "no-store",
    })
