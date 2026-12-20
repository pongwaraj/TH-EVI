"""Business filters for display and export only. Keep model categories intact."""
import re

GROUPS = {
    "restaurant": ("ร้านอาหาร", "Restaurants", "restaurant fast_food food_court ร้านอาหาร"),
    "cafe": ("คาเฟ่", "Cafés", "cafe coffee_shop คาเฟ่ ร้านกาแฟ"),
    "food": ("ร้านอาหาร/คาเฟ่ ไม่แยกประเภท", "Dining / café unspecified", "restaurant_cafe food_and_beverage"),
    "grocery": ("ร้านของชำ / สะดวกซื้อ", "Groceries & convenience", "grocery groceries convenience convenience_store minimart general ร้านของชำ"),
    "supermarket": ("ซูเปอร์มาร์เก็ต", "Supermarkets", "supermarket hypermarket"),
    "mall": ("ห้างสรรพสินค้า / ศูนย์การค้า", "Shopping malls", "mall shopping_mall shopping_center department_store community_mall ห้างสรรพสินค้า"),
    "university": ("มหาวิทยาลัย / วิทยาลัย", "Universities & colleges", "university college มหาวิทยาลัย"),
    "school": ("โรงเรียน", "Schools", "school kindergarten โรงเรียน"),
    "hotel": ("โรงแรม / ที่พัก", "Hotels & lodging", "hotel resort guest_house hostel motel accommodation โรงแรม"),
    "market": ("ตลาด", "Markets", "market marketplace local_market market_tourism"),
    "retail": ("ร้านค้าปลีกอื่น", "Other retail", "retail shop"),
    "health": ("สถานพยาบาล", "Healthcare", "hospital clinic doctors dentist"),
    "leisure": ("ท่องเที่ยว / สันทนาการ", "Tourism & leisure", "tourism attraction recreation neighborhood_recreation event_space museum park viewpoint water_park cinema theme_park zoo fitness_centre sports_hall aquarium playground"),
    "transport": ("การเดินทาง / ปั๊มน้ำมัน", "Transport & fuel", "transport airport bus_station fuel gas_station station"),
    "property": ("สำนักงาน / ที่อยู่อาศัย", "Offices & housing", "office residential apartment apartments condo condominium"),
    "other": ("อื่น ๆ / ไม่ระบุ", "Other / unspecified", ""),
}
LABELS = {key: {"th": th, "en": en} for key, (th, en, _) in GROUPS.items()}
_BY_CATEGORY = {tag: key for key, (_, _, tags) in GROUPS.items() for tag in tags.split()}


_RETAIL_CENTRES = {
    "tops_plaza_phayao", "maya_lifestyle_mall", "one_nimman", "kad_farang_village",
    "meechok_plaza", "star_avenue_arcade", "the_local_sankamphaeng", "the_kad_farang_mae_rim",
}
_MALL_NAME = re.compile(
    r"^(?:tops\s*(?:plaza|robinson)\b|robinson\b|central\s*(?:plaza|festival)\b|"
    r"ท[็๊]?อป(?:ส์)?\s*(?:พลาซ|โรบินสัน)|โรบินสัน|ศูนย์การค้า|ห้างสรรพสินค้า|ห้าง.*ดีพาร์ทเม้น)"
    r"|\b(?:shopping cent(?:er|re)|shopping mall|community mall|department store)\b"
    r"|\bplaza$"
)


def business_group(row):
    category = str(row.get("category") or "").strip().lower().replace("-", "_").replace(" ", "_")
    name = " ".join(str(row.get("name") or "").casefold().split())
    if category == "education":
        if name.startswith(("มหาวิทยาลัย", "วิทยาลัย", "university of ")) or name.endswith(" university"):
            return "university"
        if name.startswith("โรงเรียน") or name.endswith(" school"):
            return "school"
    # An explicit tenant type (cafe, hotel, etc.) takes precedence over its address.
    if category in {"lifestyle", "retail", "shop", "tourism", "recreation", "attraction",
                    "supermarket", "other", "leisure", "shopping", "commercial", ""}:
        if _MALL_NAME.search(name) or row.get("poi_id") in _RETAIL_CENTRES:
            return "mall"
    if category == "lifestyle":
        if "market" in name or "bazaar" in name or name.startswith("ตลาด"):
            return "market"
        if name.startswith(("big c ", "global house ", "thai watsadu ")):
            return "retail"
        return "leisure"
    return _BY_CATEGORY.get(category, "other")
