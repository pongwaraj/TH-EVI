"""Evidence-based sales triage only. Never convert a rank into expected sessions."""
from .competition import competitor_evidence, distance_km
from .phayao_traffic import match_counter

FIELDS = {
    "ac_rank": "ลำดับ AC", "ac_tier": "คิว AC", "ac_reason": "เหตุผล AC",
    "dc_rank": "ลำดับ DC", "dc_tier": "คิว DC", "dc_reason": "เหตุผล DC",
    "parking_spaces": "จำนวนที่จอดรถยนต์ที่รายงาน", "ev_status": "สถานะหลักฐาน EV",
    "dc_near": "จุด DC ใกล้สุดในฐานจังหวัด", "dc_km": "ระยะตรงถึง DC (กม.)",
    "traffic": "จุดนับใกล้เคียง ทล. ปี 2568", "checklist": "ข้อมูลที่ต้องสอบถาม",
    "sales_note": "ข้อสังเกตจากการตรวจสอบ", "room_source": "ที่มาจำนวนห้อง",
    "parking_source": "ที่มาที่จอดรถ", "ev_source": "ที่มาเครื่องชาร์จ", "ev_secondary": "ที่มา EV เพิ่มเติม",
    "note_source": "ที่มาข้อสังเกต", "hold": "รหัสพักการเสนอขาย",
}


def dc_inventory(stations):
    for station in stations:
        evidence = competitor_evidence(station)
        if not evidence["direct_dc_eligible"]:
            continue
        try:
            lat, lon = float(station["lat"]), float(station["lon"])
        except (TypeError, ValueError, KeyError):
            continue
        if 5 <= lat <= 21 and 97 <= lon <= 106:
            yield lat, lon, evidence["name"]


def assess(row, stations):
    lat, lon = float(row["lat"]), float(row["lon"])
    closest = min(((distance_km(lat, lon, y, x), name) for y, x, name in stations), default=None)
    if closest:
        row.update(dc_near=closest[1], dc_km=round(closest[0], 2))
    counter = match_counter(lat, lon)
    if counter:
        row["traffic"] = f"{counter['route']} กม. {counter['km']} · {counter['aadt']:,} คัน/วัน (ไม่ใช่รถเข้าโรงแรม)"
    ev = bool(row.get("ev_report"))
    row["ev_status"] = "พบรายงาน ต้องตรวจการใช้งาน" if ev else "ยังไม่ทราบว่ามีเครื่องชาร์จหรือไม่"
    if row.get("hold"):
        row.update(ac_tier="พัก", dc_tier="พัก", ac_reason=row["sales_note"], dc_reason=row["sales_note"],
                   next_step="งดเสนอจนยืนยันว่าเปิดบริการอีกครั้ง", charger_fit="พักการเสนอขาย",
                   checklist="สถานะเปิดรับผู้พักรายวัน")
        return

    spaces = int(row.get("parking_spaces") or 0)
    rooms = int(row.get("rooms") or 0)
    park = row.get("parking") or ""
    offsite = "นอกพื้นที่" in park
    onsite = "ในพื้นที่" in park
    public = "สาธารณะ" in park
    usable = bool(park) and not offsite
    ac = "C"
    if usable and row.get("phone") and rooms >= 40 and (onsite or spaces >= 15):
        ac = "A"
    elif usable and (rooms >= 10 or spaces >= 10 or onsite):
        ac = "B"
    if not row.get("phone") or 0 < spaces < 4:
        ac = "C"
    ac_reason = [f"{rooms} ห้องตามแหล่งข้อมูล" if rooms else "ยังไม่ทราบจำนวนห้อง",
                 park or "ต้องยืนยันลานจอด"]
    if ev:
        ac_reason.append("ตรวจการใช้เครื่องเดิมก่อนเสนอเพิ่ม")

    # AADT is admitted only by the existing road-segment / counter match.
    # Parking size and public access are independent prospecting signals.
    high_flow = bool(counter and counter["aadt"] >= 10000)
    near = closest and closest[0] < .5
    dc = "C"
    if usable and row.get("phone") and (spaces >= 30 or public or high_flow):
        dc = "B"
        if high_flow and (spaces >= 30 or public) and closest and not near:
            dc = "A"
    dc_reason = [row.get("traffic") or "ยังไม่มีจุดนับตรงแนวทางเข้า"]
    if spaces:
        dc_reason.append(f"รายงานรองรับรถ {spaces} คัน")
    if public:
        dc_reason.append("มีข้อมูลลานสาธารณะ")
    if near:
        dc_reason.append("มีจุด DC ภายใน 500 ม. ตรวจการเข้าถึง")
    if offsite:
        dc_reason.append("ลานนอกพื้นที่")
    has_dc = row.get("existing_dc") == "yes"
    if has_dc:
        dc = "C"
        dc_reason.append("มีรายงาน DC เดิม ตรวจยอดใช้งานก่อนเสนอขยาย")
    if not row.get("phone"):
        row["next_step"] = "ยืนยันผู้ประกอบการและเบอร์โทรก่อนติดต่อ"
    elif ev:
        row["next_step"] = "สอบถามหัวชาร์จเดิม จำนวนครั้งใช้งาน และช่วงที่มีคิว"
    elif offsite:
        row["next_step"] = "ตรวจเจ้าของลานและสิทธิ์ติดตั้ง"
    elif ac == "A" or dc == "A":
        row["next_step"] = "นัดสำรวจลานจอด ทางเข้า และกำลังไฟ"
    elif dc == "B":
        row["next_step"] = "โทรถามรถภายนอก เวลาแวะ และสิทธิ์เปิดลานสาธารณะ"
    else:
        row["next_step"] = "โทรตรวจการจอดค้างคืนและสิทธิ์ใช้ลาน"
    checks = [label for field, label in (("phone","เบอร์ติดต่อ"),("rooms","จำนวนห้อง"),
              ("parking_spaces","จำนวนช่องจอด")) if not row.get(field)]
    checks += ["กำลังและหัวที่เปิดใช้งาน" if ev else "มีเครื่องชาร์จเดิมหรือไม่",
               "ช่องค้างคืนและสิทธิ์ติดตั้ง", "รถภายนอกและเวลาแวะ", "กำลังไฟที่เหลือ"]
    if row.get("sales_note") and rooms:
        checks.insert(0, "ยืนยันจำนวนห้องเปิดขาย")
    ac_fit = "AC ตรวจโอกาสขยาย" if ev else "AC สำรวจการจอดค้างคืน"
    dc_fit = "DC สำรวจรถแวะและทางเข้า" if dc != "C" else "DC รอหลักฐานรถแวะและสิทธิ์เข้าลาน"
    if has_dc:
        dc_fit = "DC เดิม ตรวจคิวและความต้องการเพิ่มหัว"
    row.update(ac_tier=ac, dc_tier=dc, ac_reason=" · ".join(ac_reason), dc_reason=" · ".join(dc_reason),
               charger_fit=ac_fit + " / " + dc_fit, checklist=" · ".join(checks))


def prioritize(rows, reviews, stations):
    dc = list(dc_inventory(stations))
    leads = []
    for row in rows:
        if row.get("shore_m") is None:
            continue
        row.update(reviews.get(row["poi_id"], {}))
        assess(row, dc)
        if not row.get("hold"):
            leads.append(row)
    for mode in ("ac", "dc"):
        def order(row):
            rooms = int(row.get("rooms") or 0)
            spaces = int(row.get("parking_spaces") or 0)
            if mode == "ac":
                factors = (-rooms, -spaces)
            else:
                factors = (row.get("dc_km", 0) < .5, -spaces, not bool(row.get("traffic")))
            return (row[mode+"_tier"], not row.get("phone"), *factors, row["poi_id"])
        for rank, row in enumerate(sorted(leads, key=order), 1):
            row[mode+"_rank"] = rank
    return rows
