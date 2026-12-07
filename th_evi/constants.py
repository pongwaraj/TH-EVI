# TH-EVI Constants — Thailand-specific default parameters

# --- BEV Market Share (New Passenger Cars, ร.1) ---
# Source: Federation of Thai Industries (FTI), Autolife Thailand
# 2023: ~15.0%  (76,500 BEV / ~510,000 passenger cars)
# 2024: ~14.0%  (70,137 BEV / ~500,000 — subsidy transition dip)
# 2025: 19.4%   (120,301 BEV / ~620,000 passenger cars) — FTI FULL-YEAR actual
#   NOTE: prior calibration used 23.9% (a peak-month figure); corrected to the
#   full-year annual share, which is the right basis for a yearly S-curve.
# DLT Fuel_NewCar data: see data.py for parser (currently not used for calibration)

# --- 30@30 Policy Targets ---
# Target: 30% EV production by 2030 (30@30 policy)

# Thailand vehicle population (approx, 2023 baseline)
THAILAND_TOTAL_VEHICLES_2023 = 44_000_000
CHIANG_MAI_VEHICLES_2023 = 1_800_000

# --- S-Curve Adoption Parameters ---
# RE-CALIBRATED (May 2026) via scipy logistic least-squares to FTI ANNUAL points:
#   2023=15.0%, 2024=14.0% (subsidy dip), 2025=19.4%  | ceiling fixed at 85%
# Fitted result: growth_rate=0.179, midpoint_year=2032
#   -> logistic(2025)=19.1%, logistic(2030)=35.4% (consistent with 30@30 policy),
#      logistic(2035)=54%. Previous (0.30 / 2028) overshot: it implied 2030=55%.
S_CURVE = {
    "carrying_capacity": 0.85,   # 85% BEV share at saturation
    "growth_rate": 0.179,        # Re-fitted to FTI annual data
    "midpoint_year": 2032,       # 50% adoption year (was 2028 — too aggressive)
}

# Keep the public API free to accept Thai and English province names while
# making every demand path use the same calibrated parameter row.  Without a
# canonical name, an English label can silently fall through to the generic
# fleet and new-car defaults even when the Thai row has DLT calibration.
PROVINCE_CANONICAL_NAMES = {
    "เชียงใหม่": "เชียงใหม่", "Chiang Mai": "เชียงใหม่",
    "เชียงราย": "เชียงราย", "Chiang Rai": "เชียงราย",
    "ลำปาง": "ลำปาง", "Lampang": "ลำปาง",
    "ลำพูน": "ลำพูน", "Lamphun": "ลำพูน",
    "น่าน": "น่าน", "Nan": "น่าน",
    "พะเยา": "พะเยา", "Phayao": "พะเยา",
    "แพร่": "แพร่", "Phrae": "แพร่",
    "หนองคาย": "หนองคาย", "Nong Khai": "หนองคาย",
    "อุดรธานี": "อุดรธานี", "Udon Thani": "อุดรธานี",
    "ขอนแก่น": "ขอนแก่น", "Khon Kaen": "ขอนแก่น",
    "อุบลราชธานี": "อุบลราชธานี", "Ubon Ratchathani": "อุบลราชธานี",
    "ชัยภูมิ": "ชัยภูมิ", "Chaiyaphum": "ชัยภูมิ",
    "กำแพงเพชร": "กำแพงเพชร", "Kamphaeng Phet": "กำแพงเพชร",
    "แม่ฮ่องสอน": "แม่ฮ่องสอน", "Mae Hong Son": "แม่ฮ่องสอน",
    "สมุทรปราการ": "สมุทรปราการ", "Samut Prakan": "สมุทรปราการ",
    "ระยอง": "ระยอง", "Rayong": "ระยอง",
    "นครราชสีมา": "นครราชสีมา", "Nakhon Ratchasima": "นครราชสีมา",
    "นครนายก": "นครนายก", "Nakhon Nayok": "นครนายก",
    "ชัยนาท": "ชัยนาท", "Chai Nat": "ชัยนาท",
    "อุทัยธานี": "อุทัยธานี", "Uthai Thani": "อุทัยธานี",
    "อำนาจเจริญ": "อำนาจเจริญ", "Amnat Charoen": "อำนาจเจริญ",
    "สุราษฎร์ธานี": "สุราษฎร์ธานี", "Surat Thani": "สุราษฎร์ธานี",
    "ภูเก็ต": "ภูเก็ต", "Phuket": "ภูเก็ต",
    "ชลบุรี": "ชลบุรี", "Chon Buri": "ชลบุรี",
    "ศรีสะเกษ": "ศรีสะเกษ", "Si Sa Ket": "ศรีสะเกษ", "Sisaket": "ศรีสะเกษ",
    "พิษณุโลก": "พิษณุโลก", "Phitsanulok": "พิษณุโลก",
    "สระบุรี": "สระบุรี", "Saraburi": "สระบุรี",
    "จันทบุรี": "จันทบุรี", "Chanthaburi": "จันทบุรี",
}


def canonical_province_name(province: str) -> str:
    """Return the Thai canonical key used by calibrated province data."""
    if not isinstance(province, str):
        return province
    value = province.strip()
    return PROVINCE_CANONICAL_NAMES.get(value, value)

# --- EV Efficiency (Thailand context) ---
EV_EFFICIENCY_KWH_PER_KM = 0.20

# --- Charging Behavior ---
HOME_CHARGING_ACCESS = 0.45
WORK_CHARGING_ACCESS = 0.15
PUBLIC_CHARGING_PREFERENCE = 0.40

# --- DCFC Thresholds ---
DCFC_MIN_KWH = 20
DCFC_MAX_RANGE_KM = 300

# --- Provincial Adjustment Factors ---
# Multiplier applied to national S-curve BEV share to estimate province-level adoption.
# Computed from DLT April 2026: Province_BEV_share(all types) / National_BEV_share(all types)
# Bayesian-smoothed with prior_weight=500, default=0.60.
#
# RESOLVED (May 2026): The 0.40 factor mixed denominators — it divided province
# all-type BEV share (incl. motorcycles) by national all-type share, which is NOT
# comparable to the ร.1 (passenger-car) national S-curve. For ร.1 analysis the
# national new-car BEV share applies directly, so the factor is set to 1.0.
# This also reconciles the two demand pathways: LocationDemandModel (fleet_ev_share)
# and StationDemandModel (absolute EV population) now both derive from the SAME
# national new-car share accumulated into the provincial fleet.
PROVINCE_EV_FACTOR = {
    "เชียงใหม่": 1.00,   # ร.1 basis — use national S-curve directly (was 0.40, mixed-denominator)
    "ลำปาง": 0.85,       # Pilot assumption until DLT province calibration is added
    "อุดรธานี": 0.90,     # Pilot assumption: regional hub, below Chiang Mai until DLT calibration
    "ขอนแก่น": 1.00,      # Pilot assumption: major Northeast hub; keep at national curve until DLT calibration
    "พะเยา": 0.72,        # Pilot assumption: smaller northern province with Route 1 travel demand
    "หนองคาย": 0.78,      # Pilot assumption: smaller province, lifted by Route 2 border gateway demand
    "แพร่": 0.76,         # Pilot assumption: smaller northern province, lifted by Den Chai Route 11/101 gateway demand
    "เชียงราย": 0.95,     # Pilot assumption: large northern province with tourism, airport, and border gateways
    "อุบลราชธานี": 0.92,  # Pilot assumption: large regional hub with Route 24/231 and Chong Mek demand
    "ชัยภูมิ": 1.00,       # DLT Apr 2569 รย.1 BEV stock is low; calibrate fleet size and rate below
    "Chaiyaphum": 1.00,
    # DLT Apr 2569 รย.1 BEV share: 669 / 65,182 = 1.03%. Keep the national
    # passenger-car S-curve neutral and calibrate through the local fleet data.
    "กำแพงเพชร": 1.00,
    "Kamphaeng Phet": 1.00,
    "ภูเก็ต": 1.00,        # Major tourism island; DLT Apr 2026 ร.1 BEV share is already above 3%
    "Phuket": 1.00,
    "ชลบุรี": 1.00,       # DLT Apr 2569 รย.1 BEV share: 2.223%
    "Chon Buri": 1.00,
    "ศรีสะเกษ": 1.00,     # DLT Apr 2569 รย.1 BEV share: 0.89%; keep neutral and calibrate fleet size.
    "Si Sa Ket": 1.00,
    # DLT 30 Jun 2026 รย.1 BEV share: 1.7395%. Keep the national curve
    # neutral; the observed provincial stock is represented by the calibrated
    # new-car rate below rather than a mixed vehicle-class multiplier.
    "นครราชสีมา": 1.00,
    "Nakhon Ratchasima": 1.00,
    "สุราษฎร์ธานี": 1.00,    # DLT Apr 2569 รย.1 BEV share: 2.138%
    "Surat Thani": 1.00,
    "default": 1.00,
}

# --- Province-to-sheet-index mapping (for DLT .xls files) ---
PROVINCE_SHEET_INDEX = {
    "ทั่วประเทศ": 0,
    "กทม": 1,
    "ส่วนภูมิภาค": 2,
    "ชัยนาท": 3,
    "สิงห์บุรี": 4,
    "ลพบุรี": 5,
    "อ่างทอง": 6,
    "สระบุรี": 7,
    "อยุธยา": 8,
    "ปทุมธานี": 9,
    "นนทบุรี": 10,
    "สมุทรปราการ": 11,
    "ปราจีนบุรี": 12,
    "ฉะเชิงเทรา": 13,
    "ชลบุรี": 14,
    "ระยอง": 15,
    "จันทบุรี": 16,
    "ตราด": 17,
    "สระแก้ว": 18,
    "ชัยภูมิ": 19,
    "ยโสธร": 20,
    "อุบลราชธานี": 21,
    "ศรีสะเกษ": 22,
    "บุรีรัมย์": 23,
    "นครราชสีมา": 24,
    "สุรินทร์": 25,
    "อำนาจเจริญ": 26,
    "หนองบัวลำภู": 27,
    "บึงกาฬ": 28,
    "หนองคาย": 29,
    "เลย": 30,
    "อุดรธานี": 31,
    "นครพนม": 32,
    "สกลนคร": 33,
    "ขอนแก่น": 34,
    "กาฬสินธุ์": 35,
    "มหาสารคาม": 36,
    "ร้อยเอ็ด": 37,
    "มุกดาหาร": 38,
    "แม่ฮ่องสอน": 39,
    "เชียงใหม่": 40,
    "พะเยา": 41,
    "น่าน": 42,
    "ลำพูน": 43,
    "ลำปาง": 44,
    "แพร่": 45,
    "อุตรดิตถ์": 46,
    "สุโขทัย": 47,
    "ตาก": 48,
    "พิษณุโลก": 49,
    "กำแพงเพชร": 50,
    "พิจิตร": 51,
    "เพชรบูรณ์": 52,
    "นครสวรรค์": 53,
    "อุทัยธานี": 54,
    "กาญจนบุรี": 55,
    "นครปฐม": 56,
    "ราชบุรี": 57,
    "สมุทรสาคร": 58,
    "สมุทรสงคราม": 59,
    "เพชรบุรี": 60,
    "ประจวบคีรีขันธ์": 61,
    "ชุมพร": 62,
    "ระนอง": 63,
    "สุราษฎร์ธานี": 64,
    "พังงา": 65,
    "นครศรีธรรมราช": 66,
    "กระบี่": 67,
    "ภูเก็ต": 68,
    "พัทลุง": 69,
    "ตรัง": 70,
    "สตูล": 71,
    "ปัตตานี": 72,
    "ยะลา": 73,
    "นราธิวาส": 74,
}

# --- Fleet Model Parameters ---
# Annual new passenger car registrations by province (ร.1 per year)
# Annual new passenger-car registrations by province (used by the adoption
# curve). Registered BEV stock anchors are kept separately below.
PROVINCE_NEW_CAR_RATE = {
    # DLT รย.1 Lamphun: Nov 2025-Dec 2025 (61) plus Jan-Oct 2026
    # (565). Use the latest complete trailing 12 months as a constant future
    # baseline, not as a validated forecast of future registrations.
    "ลำพูน": 626,
    "Lamphun": 626,
    "เชียงใหม่": 12_362,
    "Chiang Mai": 12_362,
    "ลำปาง": 2_000,
    "อุดรธานี": 3_200,
    # Calibrated against DLT April 2569: 6,050 registered รย.1 BEVs in
    # Khon Kaen. The rate is intentionally conservative and only nudges the
    # accumulated fleet model toward the observed DLT stock.
    "ขอนแก่น": 5_200,
    "พะเยา": 900,
    "หนองคาย": 1_100,
    "แพร่": 1_000,
    "เชียงราย": 3_600,
    "อุบลราชธานี": 3_800,
    "ภูเก็ต": 4_700,       # Pilot assumption aligned to DLT Apr 2026 ร.1 BEV fleet scale
    "Phuket": 4_700,
    # Calibrated so the cumulative S-curve fleet matches 3,933 registered
    # passenger BEVs in DLT fuel30Jun26_W.xlsx (30 Jun 2026).
    "พิษณุโลก": 3_380,
    "Phitsanulok": 3_380,
    # Calibrated to DLT 30 Jun 2569: 10,712 BEVs in the รย.1 fleet.
    "ชลบุรี": 9_200,
    "Chon Buri": 9_200,
    # Calibrated to DLT Apr 2569: 556 registered passenger BEVs.
    "ศรีสะเกษ": 1_200,
    "Si Sa Ket": 1_200,
    # Calibrated to DLT 30 Jun 2026: 5,964 registered รย.1 BEVs.
    "นครราชสีมา": 5_125,
    "อำนาจเจริญ": 160,
    "Amnat Charoen": 160,
    "Nakhon Ratchasima": 5_125,
    # Calibrated to DLT Apr 2569: 3,722 registered passenger BEVs in 174,123
    # รย.1 vehicles. June 2569 extract does not contain a Surat Thani row.
    "สุราษฎร์ธานี": 3_200,
    "Surat Thani": 3_200,
    # Calibrated to DLT Apr 2569: 305 BEVs in the รย.1 passenger-car fleet.
    # This is deliberately conservative for a lower-density provincial market.
    "ชัยภูมิ": 270,
    "Chaiyaphum": 270,
    # Calibrated to DLT Apr 2569: 669 BEVs in 65,182 registered รย.1 vehicles.
    # The provincial market is kept conservative rather than borrowing a nearby
    # city or highway corridor's growth rate.
    "กำแพงเพชร": 575,
    "Kamphaeng Phet": 575,
    # Calibrated to DLT Apr 2569: 1,302 registered รย.1 BEVs in 104,017
    # passenger cars. The source extract does not include a June row.
    "สระบุรี": 1_120,
    "Saraburi": 1_120,
}
# Total passenger car fleet by province (approx)
PROVINCE_FLEET_SIZE = {
    # DLT fuel31Oct26_W.xlsx, Lamphun sheet row 8 (Ror.1), verified 2026-11-11.
    "ลำพูน": 42_138,
    "Lamphun": 42_138,
    # DLT 31 Oct 2026, รย.1 registered passenger-car fleet.
    "เชียงใหม่": 461_068,
    "Chiang Mai": 461_068,
    "ลำปาง": 100_950,  # DLT 30 Sep 2026 Ror.1 passenger cars
    "อุดรธานี": 180_000,
    # DLT April 2569 รย.1 passenger-car fleet (not all vehicle classes).
    "ขอนแก่น": 268_283,
    "พะเยา": 65_000,
    "หนองคาย": 75_000,
    "แพร่": 70_000,
    "เชียงราย": 178_675,
    "อุบลราชธานี": 220_000,
    "ภูเก็ต": 155_308,     # DLT Apr 2026 ร.1 passenger-car fleet
    "Phuket": 155_308,
    "พิษณุโลก": 153_343,  # DLT รย.1 passenger-car fleet, 30 Nov 2026
    "Phitsanulok": 153_343,
    "ชลบุรี": 440_524,   # DLT 30 Jun 2569 รย.1 passenger-car fleet
    "Chon Buri": 440_524,
    "ศรีสะเกษ": 62_499,  # DLT Apr 2569 รย.1 passenger-car fleet
    "Si Sa Ket": 62_499,
    # DLT 30 Jun 2026 รย.1 passenger-car fleet.
    "นครราชสีมา": 342_842,
    "อำนาจเจริญ": 21_531,
    "Amnat Charoen": 21_531,
    "Nakhon Ratchasima": 342_842,
    "สุราษฎร์ธานี": 174_123,
    "Surat Thani": 174_123,
    "ชัยภูมิ": 59_757,
    "Chaiyaphum": 59_757,
    # DLT April 2569 รย.1 passenger-car fleet.
    "กำแพงเพชร": 65_182,
    "Kamphaeng Phet": 65_182,
    # DLT April 2569 รย.1 passenger-car fleet.
    "สระบุรี": 104_017,
    "Saraburi": 104_017,
}

# Observed cumulative BEV fleet anchors from DLT fuel-by-type extracts.
# The forecast model uses the observed stock at the anchor year, then carries
# its existing annual adoption and scrappage curve forward.
PROVINCE_BEV_FLEET_ANCHOR = {
    "พิษณุโลก": (2026, 5_019),  # DLT รย.1 BEVs, 30 Nov 2026
    "Phitsanulok": (2026, 5_019),
    "ลำพูน": (2026, 380),  # DLT 31 Oct 2026 Ror.1 BEVs; not all-vehicle BEVs.
    "Lamphun": (2026, 380),
    "เชียงใหม่": (2026, 17_538),  # DLT รย.1 BEVs, cumulative 31 Oct 2026
    "Chiang Mai": (2026, 17_538),
    "ลำปาง": (2026, 1_725),  # DLT Ror.1, cumulative as of 30 Sep 2026
    "Lampang": (2026, 1_725),
}

# --- National Average Daily Trips per Vehicle ---
# Thailand average (based on OTP survey data)
TRIPS_PER_DAY_PER_VEHICLE = 2.5
AVG_TRIP_KM = 12.0
