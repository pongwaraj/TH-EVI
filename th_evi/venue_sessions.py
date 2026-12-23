"""Session mix scenarios, never a multiplier on existing visits."""
import re

LABELS = {
    "cooperative": "สหกรณ์", "office": "สำนักงาน", "residential": "อพาร์ตเมนต์ / คอนโด",
    "market": "ตลาดสด", "mall": "ศูนย์การค้า", "road": "จุดพักรถระหว่างจังหวัด",
    "cafe": "คาเฟ่ / ร้านอาหาร", "fuel": "ปั๊มน้ำมัน", "general": "ทั่วไป",
}
PATTERNS = {
    "cooperative": r"สหกรณ์|cooperativ|co-op",
    "residential": r"อพาร์ต|หอพัก|คอนโด|apartment|condo|residential|grand siri",
    "market": r"ตลาดสด|ตลาดเช้า|fresh.market|local.market|wet.market",
    "mall": r"ศูนย์การค้า|ห้างสรรพสินค้า|mall",
    "road": r"จุดพักรถ|rest.area|highway.service|น้ำพุร้อน",
    "fuel": r"ปั๊ม|สถานีบริการน้ำมัน|shell|ptt station|gas.station|bangchak",
    "office": r"สำนักงาน|ออฟฟิศ|office",
    "cafe": r"คาเฟ่|ร้านอาหาร|café|cafe|restaurant",
}


def classify(options, lat, lon):
    if options["venue"] != "auto":
        return options["venue"]
    text = options["venue_hint"]
    for key, pattern in PATTERNS.items():
        if re.search(pattern, text, re.I):
            return key
    if abs(lat-19.1669363)<.0001 and abs(lon-99.9106083)<.0001:
        return "cooperative"
    return "general"


def session_mix(options, lat, lon, sources, member_fraction=0.):
    venue = classify(options, lat, lon)
    local, through, visitors, destination = sources
    # The local share is a scenario. Meta Mall's Nov 13-Dec 3 statistic
    # describes ALL identified sessions there, not just residents.
    manual = options["regular_share"]
    total = sum(sources)
    members = destination * member_fraction
    destination -= members
    if manual is not None:
        basis, rate, eligible = "manual", manual, total
    elif venue == "mall":
        basis, rate, eligible = "meta_mall_proxy", 706/1210, total-members
    else:
        eligible = local
        if venue in {"office", "residential", "cooperative", "market"}:
            eligible += destination
        basis, rate = "local_scenario", .45
    regular = rate*eligible + (members if manual is None else 0.)
    if regular + 1e-9 < members:
        raise ValueError("Regular share below the confirmed member contribution")
    return dict(venue=venue, label=LABELS[venue], basis=basis, rate=rate,
                eligible=eligible, member_served=members, regular=regular, casual=max(0.,total-regular), total=total)
