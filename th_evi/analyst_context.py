"""Deterministic site guidance for Analyst. No demand uplift is inferred from a venue."""
from typing import Literal

from .competition import competitor_evidence

Business = Literal["general", "restaurant", "cafe", "hotel", "mall", "residential",
                   "hospital", "fuel", "tourism", "education", "retail", "office"]

# Label, likely customers, field check relevant to the charging decision.
PROFILES = {
    "general": ("พื้นที่ทั่วไป", "ผู้มาติดต่อและผู้ใช้รถไฟฟ้าในชุมชน", "นับรถเข้าออกและเก็บเวลาจอดจริงทั้งวันทำงานและวันหยุด"),
    "restaurant": ("ร้านอาหาร", "ลูกค้าที่จอดรถระหว่างรับประทานอาหารและผู้เดินทางที่แวะพัก",
                   "สำรวจเวลาจอดช่วงมื้อกลางวันและเย็น จัดช่องชาร์จให้หมุนเวียนได้โดยไม่กีดขวางทางเข้าร้าน"),
    "cafe": ("คาเฟ่", "ลูกค้าที่แวะซื้อเครื่องดื่มและผู้ที่นั่งทำงานในร้าน", "แยกลูกค้าที่ซื้อกลับออกจากกลุ่มที่นั่งในร้านก่อนประเมินเวลาชาร์จ"),
    "hotel": ("โรงแรม", "ผู้เข้าพักค้างคืนและผู้เดินทางที่แวะระหว่างวัน", "แยกความต้องการชาร์จ AC ข้ามคืนออกจาก DC ระหว่างวัน และตรวจสิทธิ์เข้าใช้ของบุคคลภายนอก"),
    "mall": ("ศูนย์การค้า", "ผู้ซื้อสินค้า ผู้รับประทานอาหาร และผู้ใช้บริการร้านค้า", "เปรียบเทียบรอบจอดวันธรรมดากับวันหยุด และจัดทางเดินเชื่อมจุดชาร์จกับทางเข้า"),
    "residential": ("ที่พักอาศัย", "ผู้อยู่อาศัยที่ใช้ที่จอดรถส่วนกลางและผู้มาติดต่อ", "สำรวจรถที่ไม่มีจุดชาร์จส่วนตัวและกติกาการจอดข้ามคืนก่อนเลือกกำลังชาร์จ"),
    "hospital": ("โรงพยาบาล", "ผู้มารับบริการ ญาติผู้ป่วย และบุคลากร", "แยกช่องบริการออกจากเส้นทางฉุกเฉินและสำรวจรอบจอดช่วงตรวจผู้ป่วยนอก"),
    "fuel": ("สถานีบริการน้ำมัน", "ผู้เดินทางระหว่างเมืองและผู้ขับรถเชิงพาณิชย์", "ตรวจทางเข้าออกทั้งสองทิศทาง จุดกลับรถ และความยาวแถวรอช่วงเดินทางหนาแน่น"),
    "tourism": ("แหล่งท่องเที่ยว", "นักท่องเที่ยวที่เดินทางด้วยรถส่วนตัวและรถรับส่ง", "แยกฤดูท่องเที่ยวออกจากช่วงปกติและตรวจเวลาที่ลานจอดเปิดให้บริการ"),
    "education": ("สถานศึกษา", "บุคลากร นักศึกษา และผู้ปกครอง", "แยกรถรับส่งที่จอดสั้นจากรถจอดประจำและตรวจสิทธิ์เข้าใช้ในช่วงปิดภาคเรียน"),
    "retail": ("ร้านค้าปลีก", "ลูกค้าประจำและผู้แวะซื้อสินค้าระหว่างทาง", "ตรวจสัดส่วนลูกค้าที่จอดนานพอให้ชาร์จและแยกช่องจอดออกจากจุดส่งสินค้า"),
    "office": ("สำนักงาน", "พนักงานและผู้มาติดต่อ", "เปรียบเทียบการจอดตลอดวันกับการจอดระยะสั้น และตรวจการเข้าถึงนอกเวลางาน"),
}


def station_rows(report):
    """Map context only. Preserve the narrower DC list for financial analysis."""
    from . import spatial
    pin = report.pin
    direct = {row.get("station_id") for _, row in report.rivals if row.get("station_id")}
    rows = []
    seen = set()
    for km, row in pin.nearby(spatial.load_competitors_for_province(pin.province, True), 5):
        info = competitor_evidence(row)
        key = row.get("station_id") or (row.get("name"), row["lat"], row["lon"])
        if key in seen or not info["public_active"] or (report.meta and km <= .025):
            continue
        seen.add(key)
        name = row.get("name") or "สถานีชาร์จ"
        network = info["network"]
        if network != "unknown" and network.lower() not in name.lower():
            name = f"{network} · {name}"
        eligible = key in direct
        status = "DC ในโมเดล" if eligible else "รอยืนยัน"
        if not eligible and info["charging_type"] == "ac":
            status = "AC"
        rows.append((km, row, name, info, status))
    return rows
