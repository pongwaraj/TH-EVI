"""Business filters for display and export only. Keep model categories intact."""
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
    "leisure": ("ท่องเที่ยว / สันทนาการ", "Tourism & leisure", "tourism attraction lifestyle recreation neighborhood_recreation event_space museum park"),
    "transport": ("การเดินทาง / ปั๊มน้ำมัน", "Transport & fuel", "transport airport bus_station fuel gas_station station"),
    "property": ("สำนักงาน / ที่อยู่อาศัย", "Offices & housing", "office residential apartment apartments condo condominium"),
    "other": ("อื่น ๆ / ไม่ระบุ", "Other / unspecified", ""),
}
LABELS = {key: {"th": th, "en": en} for key, (th, en, _) in GROUPS.items()}
_BY_CATEGORY = {tag: key for key, (_, _, tags) in GROUPS.items() for tag in tags.split()}


def business_group(row):
    category = str(row.get("category") or "").strip().lower().replace("-", "_").replace(" ", "_")
    return _BY_CATEGORY.get(category, "other")
