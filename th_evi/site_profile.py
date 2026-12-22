"""Advisory classification for search pins. No demand inputs or report overrides."""
import re

from .intercity import STOP_COUNTERS

# Reviewed area context, keyed by exact records rather than proximity to a road.
AREAS = {
    "Phayao/poi/mae_thong_kham_market_phayao": ("เมืองและชุมชน", "ตลาดในชุมชนแม่ต๋ำ อ.เมืองพะเยา"),
    "Lampang/poi/shell_tha_pha_thoen": ("ระหว่างจังหวัด", "จุดบริการริมทางหลวง 1 ช่วงเถิน"),
    "Lampang/poi/shell_mitre_chomphu": ("ระหว่างจังหวัด", "จุดบริการทางหลวง 1 ช่วงเกาะคา–สามัคคี"),
    **{f"Chiang Rai/poi/{key}": ("ระหว่างจังหวัด", f"จุดแวะบนทางหลวง {counter[2]}")
       for key, counter in STOP_COUNTERS.items() if counter[0] == "เชียงราย"},
}


def recommend(place, category):
    name = place["name"]
    area, reason = AREAS.get(place["id"], ("ยังไม่ระบุ", "ยังไม่มีข้อมูลยืนยันลักษณะเส้นทาง"))
    if category == "highway_service_area" and area == "ยังไม่ระบุ":
        area, reason = "ระหว่างจังหวัด", "จัดเป็นจุดบริการทางหลวงในฐานข้อมูล"
    highway = area == "ระหว่างจังหวัด"
    if category in ("local_market", "fresh_market") or re.search("ตลาดสด|ตลาดเช้า|fresh market|wet market", name, re.I):
        kind, model = "ตลาดสด", "ตลาดและชุมชน"
    elif category == "restaurant_cafe" or re.search("คาเฟ่|ร้านอาหาร|café|cafe", name, re.I):
        kind = "คาเฟ่และร้านอาหาร"
        model = "ลูกค้าร้านและรถแวะพัก" if highway else "ลูกค้าร้านและระยะเวลาจอด"
    elif category in ("gas_station", "fuel_station") or re.search(
            r"ปั๊ม|สถานีบริการน้ำมัน|\b(shell|ptt station|bangchak)\b", name, re.I):
        kind = "ปั๊มน้ำมัน"
        model = "รถเดินทางและลูกค้าในพื้นที่" if highway else "ปั๊มน้ำมัน รอยืนยันเส้นทาง"
    elif category == "highway_service_area" or re.search("จุดพักรถ|rest area", name, re.I):
        kind = "จุดพักรถ"
        model = "รถแวะพักและนักท่องเที่ยว" if "น้ำพุร้อน" in name else "รถแวะพัก"
    elif category in ("shopping_mall", "community_mall") or re.search("ศูนย์การค้า|\bmall\b", name, re.I):
        kind, model = "ศูนย์การค้า", "ลูกค้าประจำและผู้มาทำธุระ"
    else:
        kind, model = "ยังไม่ระบุประเภท", "ทั่วไป รอยืนยันประเภทสถานที่"
    return dict(venue=kind, area=area, model=model, reason=reason)
