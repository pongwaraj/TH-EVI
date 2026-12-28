"""POI and competitor spatial demand fields for click-based screening."""

from __future__ import annotations

import csv
import json
import os
import re
from functools import lru_cache
from math import cos, exp, isfinite, radians, sqrt
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen
from typing import Any

from .db import (
    BusinessAreaReference,
    ChargerCompetitor,
    DistrictNodeReference,
    HeatmapExclusionReference,
    HotZoneReference,
    POIReference,
    ReferenceDatasetRelease,
    get_session_factory,
)
from .location import LocationDemandModel
from .data import load_district_population_for_province
from .validation import station_calibration_summary
from .poi_policy import POI_CAPTURE_FACTOR, POI_CATEGORY_RULES, POI_POLICY_VERSION, poi_rule


DATA_DIR = Path(__file__).resolve().parent.parent / "data"
NATIONWIDE_KML_COMPETITOR_PATH = DATA_DIR / "competitors_thailand_kml.csv"

PROVINCE_SLUGS = {
    "เชียงใหม่": "chiang_mai",
    "Chiang Mai": "chiang_mai",
    "\u0e40\u0e0a\u0e35\u0e22\u0e07\u0e43\u0e2b\u0e21\u0e48": "chiang_mai",
    "เชียงราย": "chiang_rai",
    "Chiang Rai": "chiang_rai",
    "\u0e40\u0e0a\u0e35\u0e22\u0e07\u0e23\u0e32\u0e22": "chiang_rai",
    "ลำปาง": "lampang",
    "Lampang": "lampang",
    "\u0e25\u0e33\u0e1b\u0e32\u0e07": "lampang",
    "แพร่": "phrae",
    "Phrae": "phrae",
    "\u0e41\u0e1e\u0e23\u0e48": "phrae",
    "พะเยา": "phayao",
    "Phayao": "phayao",
    "\u0e1e\u0e30\u0e40\u0e22\u0e32": "phayao",
    "หนองคาย": "nong_khai",
    "Nong Khai": "nong_khai",
    "\u0e2b\u0e19\u0e2d\u0e07\u0e04\u0e32\u0e22": "nong_khai",
    "อุดรธานี": "udon_thani",
    "Udon Thani": "udon_thani",
    "\u0e2d\u0e38\u0e14\u0e23\u0e18\u0e32\u0e19\u0e35": "udon_thani",
    "ขอนแก่น": "khon_kaen",
    "Khon Kaen": "khon_kaen",
    "\u0e02\u0e2d\u0e19\u0e41\u0e01\u0e48\u0e19": "khon_kaen",
    "อุบลราชธานี": "ubon_ratchathani",
    "Ubon Ratchathani": "ubon_ratchathani",
    "ชัยภูมิ": "chaiyaphum",
    "Chaiyaphum": "chaiyaphum",
    "กำแพงเพชร": "kamphaeng_phet",
    "Kamphaeng Phet": "kamphaeng_phet",
    "\u0e2d\u0e38\u0e1a\u0e25\u0e23\u0e32\u0e0a\u0e18\u0e32\u0e19\u0e35": "ubon_ratchathani",
    "สมุทรปราการ": "samut_prakan",
    "Samut Prakan": "samut_prakan",
    "\u0e2a\u0e21\u0e38\u0e17\u0e23\u0e1b\u0e23\u0e32\u0e01\u0e32\u0e23": "samut_prakan",
    "ระยอง": "rayong",
    "Rayong": "rayong",
    "\u0e23\u0e30\u0e22\u0e2d\u0e07": "rayong",
    "นครราชสีมา": "nakhon_ratchasima",
    "Nakhon Ratchasima": "nakhon_ratchasima",
    "\u0e19\u0e04\u0e23\u0e23\u0e32\u0e0a\u0e2a\u0e35\u0e21\u0e32": "nakhon_ratchasima",
    "นครนายก": "nakhon_nayok",
    "Nakhon Nayok": "nakhon_nayok",
    "\u0e19\u0e04\u0e23\u0e19\u0e32\u0e22\u0e01": "nakhon_nayok",
    "Lamphun": "lamphun",
    "\u0e25\u0e33\u0e1e\u0e39\u0e19": "lamphun",
    "Phitsanulok": "phitsanulok",
    "\u0e1e\u0e34\u0e29\u0e13\u0e38\u0e42\u0e25\u0e01": "phitsanulok",
    "Chai Nat": "chai_nat",
    "\u0e0a\u0e31\u0e22\u0e19\u0e32\u0e17": "chai_nat",
    "Uthai Thani": "uthai_thani",
    "\u0e2d\u0e38\u0e17\u0e31\u0e22\u0e18\u0e32\u0e19\u0e35": "uthai_thani",
    "Nan": "nan",
    "อำนาจเจริญ": "amnat_charoen",
    "Amnat Charoen": "amnat_charoen",
    "สุราษฎร์ธานี": "surat_thani",
    "Surat Thani": "surat_thani",
    "\u0e19\u0e48\u0e32\u0e19": "nan",
    "Phuket": "phuket",
    "\u0e20\u0e39\u0e40\u0e01\u0e47\u0e15": "phuket",
    "Chon Buri": "chon_buri",
    "\u0e0a\u0e25\u0e1a\u0e38\u0e23\u0e35": "chon_buri",
    "ศรีสะเกษ": "si_sa_ket",
    "Si Sa Ket": "si_sa_ket",
    "Sisaket": "si_sa_ket",
    "จันทบุรี": "chanthaburi",
    "Chanthaburi": "chanthaburi",
    "Mae Hong Son": "mae_hong_son",
    "\u0e41\u0e21\u0e48\u0e2e\u0e48\u0e2d\u0e07\u0e2a\u0e2d\u0e19": "mae_hong_son",
    "\u004d\u0061\u0065\u0020\u0048\u006f\u006e\u0067\u0020\u0053\u006f\u006e": "mae_hong_son",
}

SLUG_TO_CANONICAL_PROVINCE = {
    "chiang_mai": "Chiang Mai",
    "chiang_rai": "Chiang Rai",
    "lampang": "Lampang",
    "lamphun": "Lamphun",
    "nan": "Nan",
    "phayao": "Phayao",
    "phrae": "Phrae",
    "nong_khai": "Nong Khai",
    "udon_thani": "Udon Thani",
    "khon_kaen": "Khon Kaen",
    "ubon_ratchathani": "Ubon Ratchathani",
    "chaiyaphum": "Chaiyaphum",
    "kamphaeng_phet": "Kamphaeng Phet",
    "mae_hong_son": "Mae Hong Son",
    "samut_prakan": "Samut Prakan",
    "rayong": "Rayong",
    "nakhon_ratchasima": "Nakhon Ratchasima",
    "nakhon_nayok": "Nakhon Nayok",
    "chai_nat": "Chai Nat",
    "uthai_thani": "Uthai Thani",
    "amnat_charoen": "Amnat Charoen",
    "surat_thani": "Surat Thani",
    "phuket": "Phuket",
    "chon_buri": "Chon Buri",
    "si_sa_ket": "Si Sa Ket",
    "chanthaburi": "Chanthaburi",
}

# The nationwide KML feed uses province names inconsistently. Keep a complete
# Thai-to-canonical map so the reference loader can serve every province even
# when a province has no dedicated seed file yet.
THAILAND_PROVINCE_PAIRS = (
    ("กรุงเทพมหานคร", "Bangkok"),
    ("กระบี่", "Krabi"),
    ("กาญจนบุรี", "Kanchanaburi"),
    ("กาฬสินธุ์", "Kalasin"),
    ("กำแพงเพชร", "Kamphaeng Phet"),
    ("ขอนแก่น", "Khon Kaen"),
    ("จันทบุรี", "Chanthaburi"),
    ("ฉะเชิงเทรา", "Chachoengsao"),
    ("ชลบุรี", "Chon Buri"),
    ("ชัยนาท", "Chai Nat"),
    ("ชัยภูมิ", "Chaiyaphum"),
    ("ชุมพร", "Chumphon"),
    ("ตรัง", "Trang"),
    ("ตราด", "Trat"),
    ("ตาก", "Tak"),
    ("นครนายก", "Nakhon Nayok"),
    ("นครปฐม", "Nakhon Pathom"),
    ("นครพนม", "Nakhon Phanom"),
    ("นครราชสีมา", "Nakhon Ratchasima"),
    ("นครศรีธรรมราช", "Nakhon Si Thammarat"),
    ("นครสวรรค์", "Nakhon Sawan"),
    ("นนทบุรี", "Nonthaburi"),
    ("นราธิวาส", "Narathiwat"),
    ("น่าน", "Nan"),
    ("บึงกาฬ", "Bueng Kan"),
    ("บุรีรัมย์", "Buri Ram"),
    ("ปทุมธานี", "Pathum Thani"),
    ("พระนครศรีอยุธยา", "Phra Nakhon Si Ayutthaya"),
    ("ประจวบคีรีขันธ์", "Prachuap Khiri Khan"),
    ("ปราจีนบุรี", "Prachin Buri"),
    ("ปัตตานี", "Pattani"),
    ("พะเยา", "Phayao"),
    ("พังงา", "Phang Nga"),
    ("พัทลุง", "Phatthalung"),
    ("พิจิตร", "Phichit"),
    ("พิษณุโลก", "Phitsanulok"),
    ("ภูเก็ต", "Phuket"),
    ("มหาสารคาม", "Maha Sarakham"),
    ("มุกดาหาร", "Mukdahan"),
    ("ยะลา", "Yala"),
    ("ยโสธร", "Yasothon"),
    ("ร้อยเอ็ด", "Roi Et"),
    ("ระนอง", "Ranong"),
    ("ระยอง", "Rayong"),
    ("ราชบุรี", "Ratchaburi"),
    ("ลพบุรี", "Lop Buri"),
    ("ลำปาง", "Lampang"),
    ("ลำพูน", "Lamphun"),
    ("ศรีสะเกษ", "Si Sa Ket"),
    ("สกลนคร", "Sakon Nakhon"),
    ("สงขลา", "Songkhla"),
    ("สตูล", "Satun"),
    ("สมุทรปราการ", "Samut Prakan"),
    ("สมุทรสงคราม", "Samut Songkhram"),
    ("สมุทรสาคร", "Samut Sakhon"),
    ("สระแก้ว", "Sa Kaeo"),
    ("สระบุรี", "Saraburi"),
    ("สิงห์บุรี", "Sing Buri"),
    ("สุพรรณบุรี", "Suphan Buri"),
    ("สุราษฎร์ธานี", "Surat Thani"),
    ("สุรินทร์", "Surin"),
    ("สุโขทัย", "Sukhothai"),
    ("หนองคาย", "Nong Khai"),
    ("หนองบัวลำภู", "Nong Bua Lamphu"),
    ("อ่างทอง", "Ang Thong"),
    ("อำนาจเจริญ", "Amnat Charoen"),
    ("อุดรธานี", "Udon Thani"),
    ("อุตรดิตถ์", "Uttaradit"),
    ("อุทัยธานี", "Uthai Thani"),
    ("อุบลราชธานี", "Ubon Ratchathani"),
    ("เชียงราย", "Chiang Rai"),
    ("เชียงใหม่", "Chiang Mai"),
    ("เพชรบุรี", "Phetchaburi"),
    ("เพชรบูรณ์", "Phetchabun"),
    ("เลย", "Loei"),
    ("แพร่", "Phrae"),
    ("แม่ฮ่องสอน", "Mae Hong Son"),
)

for thai_name, canonical_name in THAILAND_PROVINCE_PAIRS:
    province_slug = re.sub(r"[^a-z0-9]+", "_", canonical_name.lower()).strip("_")
    PROVINCE_SLUGS.setdefault(thai_name, province_slug)
    PROVINCE_SLUGS.setdefault(canonical_name, province_slug)
    SLUG_TO_CANONICAL_PROVINCE.setdefault(province_slug, canonical_name)

SCENARIO_FACTORS = {
    "conservative": 0.75,
    "base": 1.0,
    "upside": 1.25,
}
HEATMAP_MODES = {"urban", "community", "district"}

# Hot-zone demand pools are broader than individual POIs. A candidate site can
# capture only a slice of the zone field, so this sits below the POI capture
# factor but still makes click sessions respond to visible heat/zone scores.
ZONE_CAPTURE_FACTOR = 0.10
BUSINESS_AREA_CAPTURE_FACTOR = 0.12
SECONDARY_ZONE_SHARE = 0.25
SPATIAL_OVERLAP_SHARE = 0.35
MAX_COMPETITOR_PENALTY_SHARE = 0.62
LOW_RELEVANCE_DEMAND_SHARE = 0.35
LOW_RELEVANCE_MAX_SESSIONS = 6.0
SURFACE_REJECT_DISTANCE_KM = 2.8
SURFACE_LOW_RELEVANCE_DISTANCE_KM = 1.6
ZONE_ACCESS_DISTANCE_KM = 2.2
ZONE_URBAN_SCORE_THRESHOLD = 18.0
BUSINESS_AREA_URBAN_SCORE_THRESHOLD = 12.0
POI_URBAN_SCORE_THRESHOLD = 16.0
LOW_RELEVANCE_CONTEXT_DISTANCE_KM = 4.5
LOW_RELEVANCE_CONTEXT_SCORE = 4.0


def _clamp(value: float, lower: float, upper: float) -> float:
    return max(lower, min(upper, value))
WATER_QUERY_ROUNDING = 4
OVERPASS_URL = os.getenv("TH_EVI_OVERPASS_URL", "https://overpass-api.de/api/interpreter")

ACCESS_SUPPORT_CATEGORIES = {
    "community_mall",
    "neighborhood_center",
    "local_market",
    "railway_station",
    "train_station",
    "taxi_rank",
    "airport",
    "border_crossing",
    "bus_station",
    "city_center",
    "district_center",
    "event_space",
    "gas_station",
    "highway_service_area",
    "hotel",
    "hotel_condo",
    "lifestyle",
    "market_tourism",
    "office",
    "shopping_mall",
    "supermarket",
    "target_site",
    "tourism",
    "transport",
    "transport_corridor",
}

BUSINESS_AREA_TYPE_RULES = {
    "urban_fringe": {
        "suggested_location_type": "destination",
        "access_distance_km": 3.0,
    },
    "periurban_connector": {
        "suggested_location_type": "highway",
        "access_distance_km": 3.6,
    },
    "residential_school_edge": {
        "suggested_location_type": "suburban",
        "access_distance_km": 2.0,
    },
}

URBAN_SIGNAL_CATEGORIES = {
    "community_mall",
    "railway_station",
    "train_station",
    "taxi_rank",
    "airport",
    "bus_station",
    "city_center",
    "education",
    "hospital",
    "hotel",
    "hotel_condo",
    "lifestyle",
    "market_tourism",
    "office",
    "shopping_mall",
    "supermarket",
    "target_site",
    "tourism",
    "transport",
}

_ANALYSIS_ONLY_TARGET_MARKERS = (
    "candidate point",
    "analysis point",
    "analysis pin",
    "target coordinate",
    "user-supplied coordinate",
    "user-provided coordinate",
    "user_supplied_coordinate",
    "not an independent demand source",
)


def is_analysis_only_target_poi(poi: dict[str, Any]) -> bool:
    """Identify a user-selected analysis pin that must not create demand."""
    if str(poi.get("category") or "").strip() != "target_site":
        return False
    evidence = " ".join(
        str(poi.get(key) or "") for key in ("source", "notes", "demand_role")
    ).lower()
    return any(marker in evidence for marker in _ANALYSIS_ONLY_TARGET_MARKERS)

DISTRICT_NODE_RULES = {
    "district_center": (18.0, 3.6, "destination"),
    "transport_junction": (18.0, 4.0, "highway"),
    "tourism_town": (17.0, 3.5, "destination"),
    "district_mall": (18.0, 3.2, "destination"),
    "industrial_town": (18.0, 3.4, "destination"),
    "border_town": (22.0, 4.4, "highway"),
    "coverage_anchor": (14.0, 3.2, "suburban"),
}
DISTRICT_NODE_CAPTURE_FACTOR = 0.28

CONFIDENCE_MULTIPLIERS = {
    "high": 1.0,
    "medium_high": 0.9,
    "medium": 0.78,
    "low_medium": 0.62,
    "low": 0.45,
}

COMPETITOR_STATUS_MULTIPLIERS = {
    "verified": 1.0,
    "operator_dc": 1.0,
    "directory_dc": 0.72,
    "public_listing_verified_ac_only": 0.30,
    "public_listing_needs_operator_verification": 0.72,
    "operator_app_verification_needed": 0.70,
    "seed_needs_verification": 0.55,
    "poi_charger_unverified": 0.45,
    "public_listing_conflicting": 0.38,
    "osm_only_needs_operator_verification": 0.45,
}


def km_between(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    lat_km = (lat1 - lat2) * 111.0
    lon_km = (lon1 - lon2) * 111.0 * cos(radians((lat1 + lat2) / 2))
    return sqrt(lat_km * lat_km + lon_km * lon_km)


def _slug_for_province(province: str) -> str | None:
    return PROVINCE_SLUGS.get(province)


def _float_or_none(value: Any) -> float | None:
    try:
        if value in (None, ""):
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _analysis_target_rows(
    lat: float,
    lon: float,
    pois: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Return analysis pins for explanation without adding demand weight."""
    rows = []
    for poi in pois:
        if not is_analysis_only_target_poi(poi):
            continue
        poi_lat = _float_or_none(poi.get("lat"))
        poi_lon = _float_or_none(poi.get("lon"))
        if poi_lat is None or poi_lon is None:
            continue
        radius = _float_or_none(poi.get("radius_km")) or 0.0
        rows.append({
            "name": poi.get("name") or poi.get("poi_id") or "Analysis point",
            "category": poi.get("category") or "target_site",
            "distance_km": round(km_between(lat, lon, poi_lat, poi_lon), 2),
            "radius_km": radius,
            "sessions": 0.0,
            "confidence": poi.get("confidence") or "unknown",
            "is_analysis_pin": True,
        })
    rows.sort(key=lambda item: item["distance_km"])
    return rows


def _read_csv(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _canonical_province_names(province: str) -> list[str]:
    slug = _slug_for_province(province)
    names = {province}
    if slug:
        names.add(SLUG_TO_CANONICAL_PROVINCE.get(slug, province))
    return [name for name in names if name]


@lru_cache(maxsize=32)
def _has_published_database_release(province: str) -> bool:
    """Use DB-led reference rows only after a verified province release exists."""
    slug = _slug_for_province(province)
    if not slug:
        return False
    try:
        with get_session_factory()() as session:
            return (
                session.query(ReferenceDatasetRelease.id)
                .filter_by(province_slug=slug, status="published", parity_passed=True)
                .first()
                is not None
            )
    except Exception:
        return False


def _merge_rows(
    primary_rows: list[dict[str, Any]],
    secondary_rows: list[dict[str, Any]],
    id_key: str,
) -> list[dict[str, Any]]:
    merged: dict[str, dict[str, Any]] = {}
    ordered: list[dict[str, Any]] = []
    for row in primary_rows + secondary_rows:
        row_id = str(row.get(id_key) or "").strip()
        if not row_id:
            ordered.append(row)
            continue
        if row_id in merged:
            current = merged[row_id]
            for key, value in row.items():
                if current.get(key) in (None, "") and value not in (None, ""):
                    current[key] = value
            continue
        merged[row_id] = dict(row)
        ordered.append(merged[row_id])
    return ordered


def _merge_reference_rows(
    province: str,
    csv_rows: list[dict[str, Any]],
    db_rows: list[dict[str, Any]],
    id_key: str,
) -> list[dict[str, Any]]:
    """CSV is the fallback authority until verified DB parity is published."""
    if _has_published_database_release(province):
        inactive_ids = {
            str(row.get(id_key) or "").strip()
            for row in db_rows
            if row.get("active") is False and str(row.get(id_key) or "").strip()
        }
        active_db_rows = [row for row in db_rows if row.get("active") is not False]
        fallback_rows = [
            row for row in csv_rows
            if str(row.get(id_key) or "").strip() not in inactive_ids
        ]
        rows = _merge_rows(active_db_rows, fallback_rows, id_key)
    else:
        rows = _merge_rows(csv_rows, [row for row in db_rows if row.get("active") is not False], id_key)
    for row in rows:
        row.pop("active", None)
    return rows


def _load_db_pois_for_province(province: str) -> list[dict[str, Any]]:
    names = _canonical_province_names(province)
    try:
        with get_session_factory()() as session:
            rows = (
                session.query(POIReference)
                .filter(POIReference.province.in_(names))
                .all()
            )
    except Exception:
        return []
    return [
        {
            "poi_id": row.poi_id,
            "province": row.province,
            "district": row.district,
            "name": row.name,
            "category": row.category,
            "lat": row.lat,
            "lon": row.lon,
            "demand_role": row.demand_role,
            "radius_km": row.radius_km,
            "weight": row.weight,
            "source_url": row.source_url,
            "verification_status": row.verification_status,
            "confidence": row.confidence,
            "notes": row.notes,
            "active": row.active,
        }
        for row in rows
    ]


def _load_db_competitors_for_province(province: str) -> list[dict[str, Any]]:
    names = _canonical_province_names(province)
    try:
        with get_session_factory()() as session:
            rows = (
                session.query(ChargerCompetitor)
                .filter(ChargerCompetitor.province.in_(names))
                .all()
            )
    except Exception:
        return []
    return [
        {
            "station_id": row.station_id,
            "province": row.province,
            "district": row.district,
            "name": row.name,
            "operator": row.operator,
            "network": row.network,
            "lat": row.lat,
            "lon": row.lon,
            "plug_count": row.plug_count,
            "gun_count": row.gun_count,
            "ccs2": int(match[1]) if (match := re.match(
                r"^\s*(\d+)\s*x?\s*CCS2\b", row.connector_summary or "", re.I
            )) else None,
            "guns": row.gun_count,
            "max_kw": row.max_kw,
            "total_site_kw": row.total_site_kw,
            "status": row.status,
            "connector_summary": row.connector_summary,
            "power_summary": row.power_summary,
            "source_url": row.source_url,
            "dc_fast": row.dc_fast,
            "opening_hours": row.open_hours,
            "verification_status": row.verification_status,
            "confidence": row.confidence,
            "notes": row.notes,
            "active": row.active,
        }
        for row in rows
    ]


def _load_db_business_areas_for_province(province: str) -> list[dict[str, Any]]:
    names = _canonical_province_names(province)
    try:
        with get_session_factory()() as session:
            rows = (
                session.query(BusinessAreaReference)
                .filter(BusinessAreaReference.province.in_(names))
                .all()
            )
    except Exception:
        return []
    return [
        {
            "business_area_id": row.business_area_id,
            "province": row.province,
            "name": row.name,
            "area_type": row.area_type,
            "center_lat": row.center_lat,
            "center_lon": row.center_lon,
            "radius_km": row.radius_km,
            "demand_pool_conservative": row.demand_pool_conservative,
            "demand_pool_base": row.demand_pool_base,
            "demand_pool_upside": row.demand_pool_upside,
            "location_type": row.location_type,
            "confidence": row.confidence,
            "notes": row.notes,
            "last_verified_date": row.last_verified_date,
            "active": row.active,
        }
        for row in rows
    ]


def _load_db_heatmap_exclusions_for_province(province: str) -> list[dict[str, Any]]:
    names = _canonical_province_names(province)
    try:
        with get_session_factory()() as session:
            rows = (
                session.query(HeatmapExclusionReference)
                .filter(
                    HeatmapExclusionReference.province.in_(names),
                )
                .all()
            )
    except Exception:
        return []
    return [
        {
            "exclusion_id": row.exclusion_id,
            "province": row.province,
            "name": row.name,
            "center_lat": row.center_lat,
            "center_lon": row.center_lon,
            "radius_km": row.radius_km,
            "exclusion_type": row.exclusion_type,
            "confidence": row.confidence,
            "reason": row.reason,
            "last_verified_date": row.last_verified_date,
            "active": row.active,
        }
        for row in rows
    ]


def _load_db_hot_zones_for_province(province: str) -> list[dict[str, Any]]:
    names = _canonical_province_names(province)
    try:
        with get_session_factory()() as session:
            rows = (
                session.query(HotZoneReference)
                .filter(HotZoneReference.province.in_(names))
                .all()
            )
    except Exception:
        return []
    return [
        {
            "zone_id": row.zone_id,
            "province": row.province,
            "name": row.name,
            "center_lat": row.center_lat,
            "center_lon": row.center_lon,
            "radius_km": row.radius_km,
            "heat_rank": row.heat_rank,
            "demand_pool_conservative": row.demand_pool_conservative,
            "demand_pool_base": row.demand_pool_base,
            "demand_pool_upside": row.demand_pool_upside,
            "competition_pressure": row.competition_pressure,
            "capture_notes": row.capture_notes,
            "confidence": row.confidence,
            "last_verified_date": row.last_verified_date,
            "active": row.active,
        }
        for row in rows
    ]


def _load_db_district_nodes_for_province(province: str) -> list[dict[str, Any]]:
    names = _canonical_province_names(province)
    try:
        with get_session_factory()() as session:
            rows = (
                session.query(DistrictNodeReference)
                .filter(DistrictNodeReference.province.in_(names))
                .all()
            )
    except Exception:
        return []
    return [
        {
            "node_id": row.node_id,
            "province": row.province,
            "district_name": row.district_name,
            "name": row.name,
            "node_type": row.node_type,
            "lat": row.lat,
            "lon": row.lon,
            "radius_km": row.radius_km,
            "confidence_multiplier": row.confidence_multiplier,
            "confidence": row.confidence,
            "notes": row.notes,
            "active": row.active,
        }
        for row in rows
    ]


def _filter_and_dedupe_chiang_mai_competitors(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Keep one row per real Chiang Mai station and drop context-only duplicates.

    The Chiang Mai loader combines seed, detailed, Google-verified, and OSM-like
    rows. Some represent the same station from different sources, while a few are
    context anchors rather than actual charging competitors.
    """
    alias_groups = [
        {
            "ptt_ev_station_don_jan",
            "chiang_mai_kml_09fc8e737fb2",
        },
        {
            "pea_volta_hub_chiang_mai",
            "pea_volta_nong_hoi_cmh",
            "pea_volta_hub_chiangmai_gmaps",
        },
        {
            "ptt_ev_don_chan_osm",
            "ptt_ev_station_nong_hoi",
        },
        {
            "ptt_ev_city_osm",
            "ptt_ev_station_mahidon",
        },
        {
            "mg_supercharge_south_osm",
            "shell_recharge_mahidol",
        },
        {
            "charging_station_cmu",
            "egat_cmu_area_osm",
        },
        {
            "pea_volta_doi_saket_side_osm",
            "pea_volta_doi_saket",
        },
        {
            "ev_station_pluz_green_park",
            "greenbus_fair_super_charge",
            "fair_super_charge_greenbus",
        },
    ]
    alias_lookup = {
        station_id: min(group)
        for group in alias_groups
        for station_id in group
    }

    def priority(row: dict[str, Any]) -> tuple[int, int, int]:
        status = str(row.get("verification_status") or "").strip().lower()
        source_type = str(row.get("source_type") or "").strip().lower()
        source = str(row.get("source") or "").strip().lower()
        status_rank = {
            "operator_dc": 5,
            "directory_dc": 4,
            "directory_ac": 3,
            "directory_pending": 2,
            "verified": 5,
            "partial": 4,
            "public_listing_verified_ac_only": 3,
            "public_listing_needs_operator_verification": 2,
            "operator_app_verification_needed": 2,
            "seed_needs_verification": 1,
        }.get(status, 0)
        source_rank = 1 if source_type in {"official", "directory", "news", "website"} or source == "cmhy.city" else 0
        power_rank = int(_parse_power_kw(row))
        return (status_rank, source_rank, power_rank)

    best_by_key: dict[str, dict[str, Any]] = {}
    for row in rows:
        if str(row.get("verification_status") or "").strip().lower() == "context":
            continue
        if str(row.get("connector_summary") or "").strip().lower() == "not_charger":
            continue
        station_id = str(row.get("station_id") or "").strip()
        if station_id in {
            "byd_city_osm",
            "mg_supercharge_city_osm",
            "chiang_mai_kml_1193022ca11b",
        }:
            continue
        source_type = str(row.get("source_type") or "").strip().lower()
        operator = str(row.get("operator") or "").strip().lower()
        network = str(row.get("network") or "").strip().lower()
        if (source_type == "osm" or station_id.startswith("osm_")) and operator in {"", "unknown"} and network in {"", "unknown"}:
            continue
        if network == "private / hotel" and str(row.get("verification_status") or "").strip().lower() not in {"verified", "partial"}:
            continue

        if not station_id:
            continue
        key = alias_lookup.get(station_id, station_id)
        current = best_by_key.get(key)
        if current is None or priority(row) > priority(current):
            best_by_key[key] = row

    return list(best_by_key.values())


def _filter_and_dedupe_nakhon_ratchasima_competitors(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Prefer named public Korat/Pak Chong stations over overlapping audit placeholders."""

    skip_station_ids = {
        "nrm_ev_station_pluz_the_mall_seed",
        "nrm_pea_volta_korat_city_seed",
        "nrm_mg_supercharge_korat_seed",
        "nrm_ev_station_pluz_pakchong_seed",
    }

    alias_groups = [
        {
            "nrm_ev_station_pluz_the_mall_seed",
            "ptt_charging_station_korat_1",
        },
        {
            "nrm_elexa_suranaree_seed",
            "elexa_korat_nong_chabok",
        },
        {
            "nrm_ev_station_pluz_pakchong_seed",
            "elexa_pak_chong_2",
            "elex_by_egat_pak_chong",
        },
        {
            "nrm_pea_volta_korat_city_seed",
            "terminal_21_korat_kmz",
        },
        {
            "nrm_mg_supercharge_korat_seed",
            "terminal_21_korat_kmz",
            "ptt_charging_station_korat_1",
        },
    ]
    alias_lookup = {
        station_id: min(group)
        for group in alias_groups
        for station_id in group
    }

    def priority(row: dict[str, Any]) -> tuple[int, int, int]:
        status = str(row.get("verification_status") or "").strip().lower()
        source = str(row.get("source") or "").strip().lower()
        source_type = str(row.get("source_type") or "").strip().lower()
        status_rank = {
            "verified": 5,
            "partial": 4,
            "public_listing_verified_ac_only": 3,
            "public_listing_needs_operator_verification": 3,
            "operator_app_verification_needed": 1,
            "seed_needs_verification": 1,
        }.get(status, 0)
        source_rank = 1 if source == "spotmycharge" or source_type in {"public_listing_exact", "official_reference"} else 0
        power_rank = int(_parse_power_kw(row))
        return (status_rank, source_rank, power_rank)

    best_by_key: dict[str, dict[str, Any]] = {}
    for row in rows:
        station_id = str(row.get("station_id") or "").strip()
        if not station_id:
            continue
        if station_id in skip_station_ids:
            continue
        key = alias_lookup.get(station_id, station_id)
        current = best_by_key.get(key)
        if current is None or priority(row) > priority(current):
            best_by_key[key] = row

    return list(best_by_key.values())


def _filter_and_dedupe_phitsanulok_competitors(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Drop unverified inferred pins once a named official station is available."""

    skip_station_ids = {
        "phitsanulok_pea_volta_headquarters_001",
        "phitsanulok_pea_volta_wangthong_002",
        "phitsanulok_pea_volta_bangrakam_003",
        "phitsanulok_evpluz_ptt_bypass_004",
        "phitsanulok_evpluz_ptt_highway11_005",
        "phitsanulok_evpluz_ptt_nu_006",
        "phitsanulok_evpluz_ptt_highway12_007",
        "phitsanulok_ptt_ev_central_008",
        "phitsanulok_ea_anywhere_009",
        "phitsanulok_mg_charge_dealer_010",
        "phitsanulok_evolt_city_012",
        "phitsanulok_elexa_013",
        "phitsanulok_rever_dealer_011",
    }
    return [
        row
        for row in rows
        if str(row.get("station_id") or "").strip() not in skip_station_ids
    ]


def _filter_and_dedupe_khon_kaen_competitors(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Prefer exact Central/urban competitors over overlapping Khon Kaen audit placeholders."""

    skip_station_ids = {
        "evolt_central_khon_kaen_seed",
    }
    return [
        row
        for row in rows
        if str(row.get("station_id") or "").strip() not in skip_station_ids
    ]


def _filter_and_dedupe_rayong_competitors(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Hide generic Pluak Daeng placeholders when named public KMZ stations cover the same catchment."""

    skip_station_ids = {
        "ry_ev_station_pluz_pluakdaeng_seed",
        "ry_mg_supercharge_pluakdaeng_seed",
    }
    return [
        row
        for row in rows
        if str(row.get("station_id") or "").strip() not in skip_station_ids
    ]


@lru_cache(maxsize=32)
def load_pois_for_province(province: str) -> list[dict[str, Any]]:
    slug = _slug_for_province(province)
    if not slug:
        return []
    csv_rows = _read_csv(DATA_DIR / f"poi_{slug}_seed.csv")
    if slug == "lampang" and not csv_rows:
        csv_rows.extend(_read_csv(DATA_DIR / "poi_lampang_city_seed.csv"))
    db_rows = _load_db_pois_for_province(province)
    rows = _filter_retired_reference_rows(slug, _merge_reference_rows(province, csv_rows, db_rows, "poi_id"), "poi_id")
    # Published Phayao snapshots classified this attraction as recreation.
    # Preserve published geometry, inactive flags and unrelated recreation POIs.
    if slug == "phayao":
        for row in rows:
            if row.get("poi_id") == "kwan_phayao_lakefront" and row.get("category") == "recreation":
                row["category"] = "tourism"
    return rows


def _filter_retired_reference_rows(slug: str, rows: list[dict[str, Any]], id_key: str) -> list[dict[str, Any]]:
    """Keep explicitly retired seed IDs out of CSV/old-DB fallback merges.

    This is a reviewed data correction, not proximity deduplication: legitimate
    nearby stations remain separate. Historical rows are not deleted from DB.
    """
    path = DATA_DIR / f"reference_retirements_{slug}.json"
    if not path.exists():
        return rows
    retired = set(json.loads(path.read_text(encoding="utf-8")).get(id_key, []))
    return [row for row in rows if str(row.get(id_key) or "").strip() not in retired]


def _review_cm_inventory(rows):
    """Apply dated branch-level evidence before merging published database rows."""
    path = DATA_DIR / "chiang_mai_competitor_review_20261213.json"
    if not path.exists():
        return rows
    review = json.loads(path.read_text(encoding="utf8"))
    result = []
    for source in rows:
        record = review["stations"].get(source.get("station_id"))
        if not record:
            result.append(source)
            continue
        row = {**source, **record, "reviewed_on": review["reviewed_on"]}
        kind = record["kind"]
        row.update(verification_status=record.get("source_grade", "directory") + "_" + kind,
                   max_kw=record.get("max_kw"), guns=record.get("guns"), gun_count=record.get("guns"),
                   dc_fast={"dc":True, "ac":False}.get(kind), power_summary="",
                   connector_summary={"dc":"DC", "ac":"AC Type 2"}.get(kind, ""))
        if kind == "pending":
            row["access_scope"] = record.get("access_scope", "pending_review")
        result.append(row)
    return result


def load_competitors_for_province(province: str, include_nationwide_kml: bool = True) -> list[dict[str, Any]]:
    """Share one cache key for omitted, positional and keyword flags."""
    return _competitor_inventory(province, include_nationwide_kml)


@lru_cache(maxsize=64)
def _competitor_inventory(
    province: str,
    include_nationwide_kml: bool = True,
) -> list[dict[str, Any]]:
    """Load displayed competitors, optionally excluding unverified KML imports.

    Nationwide KML records are useful for map context, but remain excluded from
    demand penalties and heat-map bounds until an operator verifies them.
    """
    slug = _slug_for_province(province)
    if not slug:
        return []

    rows = _read_csv(DATA_DIR / f"competitors_{slug}_seed.csv")
    detailed = DATA_DIR / f"competitors_{slug}_detailed.csv"
    if detailed.exists():
        rows.extend(_read_csv(detailed))
    google_verified = DATA_DIR / f"competitors_{slug}_google_verified.csv"
    if google_verified.exists():
        rows.extend(_read_csv(google_verified))
    # Reviewed AC-only/context inventories are displayed alongside nationwide
    # map context, but are not fed into legacy DC demand penalties or bounds.
    if include_nationwide_kml:
        rows.extend(_read_csv(DATA_DIR / f"competitors_{slug}_inventory.csv"))
    if include_nationwide_kml and NATIONWIDE_KML_COMPETITOR_PATH.exists():
        canonical_province = SLUG_TO_CANONICAL_PROVINCE.get(slug, province)
        rows.extend(
            row
            for row in _read_csv(NATIONWIDE_KML_COMPETITOR_PATH)
            if str(row.get("province") or "").strip() == canonical_province
        )
    if slug == "chiang_mai":
        rows = _review_cm_inventory(rows)
    rows = _merge_reference_rows(province, rows, _load_db_competitors_for_province(province), "station_id")
    rows = _filter_retired_reference_rows(slug, rows, "station_id")
    if slug == "chiang_mai":
        # Resolve reviewed branches after the DB merge so both map surfaces
        # use the same connector evidence. Keep closed and private flags.
        path = DATA_DIR / "san_sai_station_review.json"
        review = json.loads(path.read_text(encoding="utf8")) if path.exists() else {}
        for row in rows:
            item = review.get(row.get("station_id"))
            if item:
                row.update(item)
                row.update(name=item["display_name"], gun_count=item["guns"],
                           connector_summary="DC" if item["kind"] == "dc" else "AC Type 2",
                           dc_fast=item["kind"] == "dc", power_summary="")
        rows = _filter_and_dedupe_chiang_mai_competitors(rows)
    elif slug == "nakhon_ratchasima":
        rows = _filter_and_dedupe_nakhon_ratchasima_competitors(rows)
    elif slug == "phitsanulok":
        rows = _filter_and_dedupe_phitsanulok_competitors(rows)
    elif slug == "khon_kaen":
        rows = _filter_and_dedupe_khon_kaen_competitors(rows)
    elif slug == "rayong":
        rows = _filter_and_dedupe_rayong_competitors(rows)
    return rows


load_competitors_for_province.cache_clear = _competitor_inventory.cache_clear
load_competitors_for_province.cache_info = _competitor_inventory.cache_info


@lru_cache(maxsize=32)
def load_hot_zones_for_province(province: str) -> list[dict[str, Any]]:
    slug = _slug_for_province(province)
    if not slug:
        return []
    csv_rows = _read_csv(DATA_DIR / f"hot_zones_{slug}.csv")
    db_rows = _load_db_hot_zones_for_province(province)
    return _merge_reference_rows(province, csv_rows, db_rows, "zone_id")


@lru_cache(maxsize=32)
def load_business_areas_for_province(province: str) -> list[dict[str, Any]]:
    slug = _slug_for_province(province)
    if not slug:
        return []
    csv_rows = _read_csv(DATA_DIR / f"business_areas_{slug}.csv")
    db_rows = _load_db_business_areas_for_province(province)
    return _merge_reference_rows(province, csv_rows, db_rows, "business_area_id")


@lru_cache(maxsize=32)
def load_heatmap_exclusions_for_province(province: str) -> list[dict[str, Any]]:
    slug = _slug_for_province(province)
    if not slug:
        return []
    csv_rows = _read_csv(DATA_DIR / f"heatmap_exclusions_{slug}.csv")
    db_rows = _load_db_heatmap_exclusions_for_province(province)
    return _merge_reference_rows(province, csv_rows, db_rows, "exclusion_id")


@lru_cache(maxsize=32)
def load_district_nodes_for_province(province: str) -> list[dict[str, Any]]:
    slug = _slug_for_province(province)
    if not slug:
        return []
    csv_rows = _read_csv(DATA_DIR / f"district_nodes_{slug}.csv")
    db_rows = _load_db_district_nodes_for_province(province)
    return _merge_reference_rows(province, csv_rows, db_rows, "node_id")


POPULATION_WEIGHT_MIN = 0.75
POPULATION_WEIGHT_MAX = 1.35


def _compute_population_weight(population: int | None, all_populations: list[int]) -> float:
    """Map a district's population to a bounded multiplier using percentile.

    Returns a weight in [POPULATION_WEIGHT_MIN, POPULATION_WEIGHT_MAX].
    Returns 1.0 if population is missing or no district populations available.
    """
    if population is None or not all_populations:
        return 1.0
    sorted_pops = sorted(all_populations)
    rank = sum(1 for p in sorted_pops if p <= population) - 1
    max_rank = max(len(sorted_pops) - 1, 1)
    percentile = rank / max_rank
    return round(POPULATION_WEIGHT_MIN + percentile * (POPULATION_WEIGHT_MAX - POPULATION_WEIGHT_MIN), 4)


def enrich_district_nodes_with_population(province: str, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Add population and population_weight to district node rows.

    Matches district_name to ADM2 district population data.
    Population weight is a bounded multiplier [0.75, 1.35] based on
    district population percentile within the province.

    Never deletes rows. Unmatched districts get population_weight=1.0.
    """
    pop_df = load_district_population_for_province(province)
    if pop_df.empty:
        for row in rows:
            row["population"] = None
            row["population_weight"] = 1.0
        return rows

    pop_lookup = dict(zip(pop_df["district"], pop_df["population"]))
    all_populations = list(pop_df["population"])
    district_population_aliases = {
        # Hin Kong is a town/subdistrict node inside Nong Khae District; DOPA
        # publishes the population at district level for this extract.
        "Hin Kong": "Nong Khae",
    }

    for row in rows:
        district = str(row.get("district_name") or "").strip()
        population = pop_lookup.get(district)
        if population is None:
            population = pop_lookup.get(district_population_aliases.get(district, ""))
        if population is None:
            row["population"] = None
            row["population_weight"] = 1.0
        else:
            row["population"] = population
            row["population_weight"] = _compute_population_weight(population, all_populations)
    return rows


@lru_cache(maxsize=32)
def load_enriched_district_nodes(province: str) -> list[dict[str, Any]]:
    """Load district nodes with population enrichment applied."""
    rows = load_district_nodes_for_province(province)
    return enrich_district_nodes_with_population(province, rows)


def _confidence_multiplier(value: str | None) -> float:
    return CONFIDENCE_MULTIPLIERS.get(str(value or "").strip(), 0.65)


def _poi_rule(category: str | None) -> tuple[float, float]:
    rule = poi_rule(category)
    return rule.weight, rule.radius_km


def _nearest_distance_km(
    lat: float,
    lon: float,
    rows: list[dict[str, Any]],
    *,
    lat_key: str = "lat",
    lon_key: str = "lon",
    category_filter: set[str] | None = None,
) -> float | None:
    nearest = None
    for row in rows:
        if category_filter and str(row.get("category") or "").strip() not in category_filter:
            continue
        row_lat = _float_or_none(row.get(lat_key))
        row_lon = _float_or_none(row.get(lon_key))
        if row_lat is None or row_lon is None:
            continue
        distance = km_between(lat, lon, row_lat, row_lon)
        if nearest is None or distance < nearest:
            nearest = distance
    return nearest


def _post_json(url: str, data: str, timeout: float = 4.0) -> dict[str, Any]:
    request = Request(
        url,
        data=data.encode("utf-8"),
        headers={
            "Content-Type": "application/x-www-form-urlencoded; charset=utf-8",
            "User-Agent": "TH-EVI/0.2 water-check",
        },
        method="POST",
    )
    with urlopen(request, timeout=timeout) as response:
        return json.load(response)


def _water_query(lat: float, lon: float) -> str:
    return f"""
[out:json][timeout:4];
is_in({lat},{lon})->.a;
(
  way(pivot.a)["natural"="water"];
  relation(pivot.a)["natural"="water"];
  way(pivot.a)["water"];
  relation(pivot.a)["water"];
  way(pivot.a)["waterway"="riverbank"];
  relation(pivot.a)["waterway"="riverbank"];
  way(pivot.a)["landuse"="reservoir"];
  relation(pivot.a)["landuse"="reservoir"];
);
out tags 1;
""".strip()


def _building_query(lat: float, lon: float) -> str:
    return f"""
[out:json][timeout:4];
is_in({lat},{lon})->.a;
(
  way(pivot.a)["building"];
  relation(pivot.a)["building"];
  way(pivot.a)["building:part"];
  relation(pivot.a)["building:part"];
);
out tags 1;
""".strip()


@lru_cache(maxsize=2048)
def lookup_water_surface(lat_key: float, lon_key: float) -> dict[str, Any]:
    lat = round(lat_key, WATER_QUERY_ROUNDING)
    lon = round(lon_key, WATER_QUERY_ROUNDING)
    try:
        payload = _post_json(OVERPASS_URL, f"data={_water_query(lat, lon)}")
    except (TimeoutError, URLError, OSError, json.JSONDecodeError) as exc:
        return {
            "is_water": False,
            "surface_type": "unknown",
            "reason": None,
            "warning": f"Water-layer lookup unavailable: {type(exc).__name__}.",
            "feature_name": None,
        }

    elements = payload.get("elements") or []
    if not elements:
        return {
            "is_water": False,
            "surface_type": "land_or_unclassified",
            "reason": None,
            "warning": None,
            "feature_name": None,
        }

    tags = elements[0].get("tags") or {}
    feature_name = tags.get("name") or tags.get("water") or tags.get("natural")
    return {
        "is_water": True,
        "surface_type": "water",
        "reason": "Point falls inside an OSM water polygon.",
        "warning": None,
        "feature_name": feature_name,
    }


@lru_cache(maxsize=2048)
def lookup_building_surface(lat_key: float, lon_key: float) -> dict[str, Any]:
    lat = round(lat_key, WATER_QUERY_ROUNDING)
    lon = round(lon_key, WATER_QUERY_ROUNDING)
    try:
        payload = _post_json(OVERPASS_URL, f"data={_building_query(lat, lon)}")
    except (TimeoutError, URLError, OSError, json.JSONDecodeError) as exc:
        return {
            "is_building": False,
            "surface_type": "unknown",
            "reason": None,
            "warning": f"Building-layer lookup unavailable: {type(exc).__name__}.",
            "feature_name": None,
        }

    elements = payload.get("elements") or []
    if not elements:
        return {
            "is_building": False,
            "surface_type": "land_or_unclassified",
            "reason": None,
            "warning": None,
            "feature_name": None,
        }

    tags = elements[0].get("tags") or {}
    feature_name = tags.get("name") or tags.get("building") or tags.get("building:part")
    return {
        "is_building": True,
        "surface_type": "building",
        "reason": "Point falls inside an OSM building footprint.",
        "warning": None,
        "feature_name": feature_name,
    }


def poi_attraction_field(
    lat: float,
    lon: float,
    pois: list[dict[str, Any]],
    max_distance_km: float = 10.0,
) -> tuple[float, list[dict[str, Any]]]:
    contributions = []
    for poi in pois:
        # The analysis pin describes where the user wants to test a site. It is
        # not evidence that vehicles already visit that point. Real venues
        # tagged target_site remain eligible when their source/notes describe
        # an independently observed destination.
        if is_analysis_only_target_poi(poi):
            continue
        if str(poi.get("verification_status") or "").lower() in {"closed", "removed", "inactive", "planned"}:
            continue
        if str(poi.get("public_access", "")).lower() in {"false", "no", "private", "0"}:
            continue
        poi_lat = _float_or_none(poi.get("lat"))
        poi_lon = _float_or_none(poi.get("lon"))
        if poi_lat is None or poi_lon is None:
            continue
        if not (isfinite(poi_lat) and isfinite(poi_lon) and -90 <= poi_lat <= 90 and -180 <= poi_lon <= 180):
            continue

        distance = km_between(lat, lon, poi_lat, poi_lon)
        if distance > max_distance_km:
            continue

        rule = poi_rule(poi.get("category"))
        base_sessions, radius = rule.weight, rule.radius_km
        if distance > radius * 2:
            continue
        confidence = _confidence_multiplier(poi.get("confidence"))
        source = str(poi.get("source") or "").lower()
        if any(marker in source for marker in ("seed_estimate", "seed coordinate")):
            confidence = min(confidence, CONFIDENCE_MULTIPLIERS["low_medium"])
        weight = exp(-((distance / max(radius, 0.1)) ** 2))
        sessions = base_sessions * confidence * weight
        if sessions <= 0.2:
            continue

        contributions.append({
            "poi_id": poi.get("poi_id") or poi.get("name") or "POI",
            "name": poi.get("name") or poi.get("poi_id") or "POI",
            "category": poi.get("category") or "unknown",
            "distance_km": round(distance, 2),
            "radius_km": radius,
            "sessions": round(sessions, 1),
            "confidence": poi.get("confidence") or "medium",
            "evidence_multiplier": confidence,
            "tier": rule.tier,
            "demand_role": rule.role,
            "score_semantics": "relative_poi_evidence_not_sessions",
            "policy_version": POI_POLICY_VERSION,
            "source": poi.get("source"),
            "_lat": poi_lat,
            "_lon": poi_lon,
            "_score": sessions,
        })

    contributions.sort(key=lambda item: (-item["_score"], str(item["poi_id"]), item["_lat"], item["_lon"]))
    unique = {}
    for item in contributions:
        unique.setdefault((item["poi_id"], item["_lat"], item["_lon"]), item)
    contributions = list(unique.values())
    # A mall and its tenants or a terminal and its pickup pins share trips.
    # Cluster around the strongest anchor, not a transitive chain of shops.
    clusters = []
    for item in contributions:
        cluster = next((group for group in clusters if km_between(
            item["_lat"], item["_lon"], group[0]["_lat"], group[0]["_lon"]
        ) <= 0.35), None)
        if cluster is None:
            clusters.append([item])
        else:
            cluster.append(item)
    cluster_scores = [group[0]["_score"] + min(
        sum(item["_score"] for item in group[1:]) * 0.10,
        group[0]["_score"] * 0.25,
    ) for group in clusters]
    order = sorted(range(len(clusters)), key=lambda i: (-cluster_scores[i], str(clusters[i][0]["poi_id"])))
    total = 0.0
    if order:
        primary = cluster_scores[order[0]]
        unbounded = primary + sum(cluster_scores[i] for i in order[1:]) * SECONDARY_ZONE_SHARE
        total = min(unbounded, primary * 1.75)
        scale = total / unbounded
        for rank, i in enumerate(order):
            group = clusters[i]
            secondary = sum(item["_score"] for item in group[1:])
            secondary_factor = min(0.10, group[0]["_score"] * 0.25 / secondary) if secondary else 0
            for j, item in enumerate(group):
                item["cluster_id"] = str(group[0]["poi_id"])
                item["effective_score"] = item["_score"] * (1 if j == 0 else secondary_factor) * (1 if rank == 0 else SECONDARY_ZONE_SHARE) * scale
    for item in contributions:
        for key in ("_lat", "_lon", "_score"):
            item.pop(key)
    return round(total, 1), contributions


def zone_influence_field(
    lat: float,
    lon: float,
    zones: list[dict[str, Any]],
    scenario: str = "base",
) -> tuple[float, list[dict[str, Any]]]:
    """Return hot-zone field score using the same decay shape as the heat map."""
    total = 0.0
    contributions = []
    scenario_key = f"demand_pool_{scenario}"
    for zone in zones:
        zone_lat = _float_or_none(zone.get("center_lat"))
        zone_lon = _float_or_none(zone.get("center_lon"))
        radius = _float_or_none(zone.get("radius_km"))
        demand_pool = _float_or_none(zone.get(scenario_key))
        if zone_lat is None or zone_lon is None or radius is None or demand_pool is None:
            continue

        radius = max(radius, 0.1)
        distance = km_between(lat, lon, zone_lat, zone_lon)
        if distance > radius:
            continue

        weight = max(0.0, 1.0 - distance / radius) ** 2
        confidence_multiplier = _confidence_multiplier(zone.get("confidence"))
        score = demand_pool * weight * confidence_multiplier
        if score <= 0.2:
            continue

        total += score
        contributions.append({
            "name": zone.get("name") or zone.get("zone_id") or "Hot zone",
            "distance_km": round(distance, 2),
            "radius_km": round(radius, 1),
            "zone_score": round(score, 1),
            "competition_pressure": zone.get("competition_pressure") or "unknown",
            "confidence": zone.get("confidence") or "medium",
            "confidence_multiplier": round(confidence_multiplier, 2),
        })

    contributions.sort(key=lambda item: item["zone_score"], reverse=True)
    if contributions:
        primary = contributions[0]["zone_score"]
        secondary = max(0.0, total - primary) * SECONDARY_ZONE_SHARE
        total = primary + secondary
    return round(total, 1), contributions


def business_area_field(
    lat: float,
    lon: float,
    business_areas: list[dict[str, Any]],
    scenario: str = "base",
) -> tuple[float, list[dict[str, Any]]]:
    total = 0.0
    contributions = []
    scenario_key = f"demand_pool_{scenario}"
    for area in business_areas:
        area_lat = _float_or_none(area.get("center_lat"))
        area_lon = _float_or_none(area.get("center_lon"))
        radius = _float_or_none(area.get("radius_km"))
        demand_pool = _float_or_none(area.get(scenario_key))
        if area_lat is None or area_lon is None or radius is None or demand_pool is None:
            continue

        area_type = str(area.get("area_type") or "urban_fringe").strip()
        rules = BUSINESS_AREA_TYPE_RULES.get(area_type, BUSINESS_AREA_TYPE_RULES["urban_fringe"])
        radius = max(radius, 0.1)
        distance = km_between(lat, lon, area_lat, area_lon)
        if distance > radius * 1.7:
            continue

        weight = max(0.0, 1.0 - distance / (radius * 1.7)) ** 2
        confidence_multiplier = _confidence_multiplier(area.get("confidence"))
        score = demand_pool * weight * confidence_multiplier
        if score <= 0.2:
            continue

        total += score
        contributions.append({
            "name": area.get("name") or area.get("business_area_id") or "Business area",
            "area_type": area_type,
            "distance_km": round(distance, 2),
            "radius_km": round(radius, 1),
            "area_score": round(score, 1),
            "confidence": area.get("confidence") or "medium",
            "confidence_multiplier": round(confidence_multiplier, 2),
            "suggested_location_type": rules["suggested_location_type"],
        })

    contributions.sort(key=lambda item: item["area_score"], reverse=True)
    if contributions:
        primary = contributions[0]["area_score"]
        secondary = max(0.0, total - primary) * SECONDARY_ZONE_SHARE
        total = primary + secondary
    return round(total, 1), contributions


def district_node_field(
    lat: float,
    lon: float,
    district_nodes: list[dict[str, Any]],
) -> tuple[float, list[dict[str, Any]]]:
    total = 0.0
    contributions = []
    for node in district_nodes:
        node_lat = _float_or_none(node.get("lat"))
        node_lon = _float_or_none(node.get("lon"))
        if node_lat is None or node_lon is None:
            continue

        node_type = str(node.get("node_type") or "coverage_anchor").strip()
        base_sessions, default_radius, suggested_location_type = DISTRICT_NODE_RULES.get(
            node_type,
            DISTRICT_NODE_RULES["coverage_anchor"],
        )
        radius = _float_or_none(node.get("radius_km")) or default_radius
        confidence = _float_or_none(node.get("confidence_multiplier")) or 1.0
        population_weight = _float_or_none(node.get("population_weight")) or 1.0
        distance = km_between(lat, lon, node_lat, node_lon)
        if distance > radius * 1.5:
            continue

        weight = exp(-((distance / max(radius, 0.1)) ** 2))
        sessions = base_sessions * confidence * population_weight * weight
        if sessions <= 0.15:
            continue

        total += sessions
        contributions.append({
            "name": node.get("name") or node.get("district_name") or node.get("node_id") or "District node",
            "district_name": node.get("district_name") or "",
            "node_type": node_type,
            "distance_km": round(distance, 2),
            "radius_km": round(radius, 1),
            "sessions": round(sessions, 1),
            "population": node.get("population"),
            "population_weight": round(population_weight, 3),
            "suggested_location_type": suggested_location_type,
        })

    contributions.sort(key=lambda item: item["sessions"], reverse=True)
    return round(total, 1), contributions


def _reported_power_kw(row: dict[str, Any]) -> float | None:
    power_text = str(row.get("power_summary") or "")
    # A station-wide power figure is not the rating of each connector.
    site_totals = {
        float(m.group(1)) for m in re.finditer(
            r"(\d+(?:\.\d+)?)\s*kW\s*(?:site\s+power|total)", power_text, re.I
        )
    }
    for key in ("max_kw", "power_kw", "kw"):
        value = _float_or_none(row.get(key))
        if value and value not in site_totals:
            return value
    # A separately specified cabinet rating is usable, even alongside a
    # station total (e.g. "900 kW total; 5x180 kW cabinets").
    cabinet = re.search(r"\b\d+\s*[x×]\s*(\d+(?:\.\d+)?)\s*kW\s*(?:cabinets?|units?)", power_text, re.I)
    if cabinet:
        return float(cabinet.group(1))
    text = " ".join(str(row.get(key, "")) for key in ("power_summary", "connector_summary"))
    for token in text.replace(";", " ").replace(",", " ").split():
        try:
            value = float(token)
        except ValueError:
            continue
        if 20 <= value <= 1000 and value not in site_totals:
            return value
    return None


def _parse_power_kw(row: dict[str, Any]) -> float:
    reported = _reported_power_kw(row)
    return reported if reported is not None else 120.0


def _parse_guns(row: dict[str, Any]) -> int:
    for key in ("guns", "connector_count", "capacity"):
        value = _float_or_none(row.get(key))
        if value:
            return max(1, int(value))
    text = " ".join(str(row.get(key, "")) for key in ("connector_summary", "power_summary"))
    lowered = text.lower()
    if "x6" in lowered or "6 guns" in lowered:
        return 6
    if "x4" in lowered or "4 guns" in lowered:
        return 4
    if "x2" in lowered or "2 guns" in lowered:
        return 2
    return 2


def _competitor_status_multiplier(status: str | None) -> float:
    return COMPETITOR_STATUS_MULTIPLIERS.get(str(status or "").strip(), 0.60)


def competitor_penalty_field(
    lat: float,
    lon: float,
    competitors: list[dict[str, Any]],
    max_distance_km: float = 12.0,
) -> tuple[float, list[dict[str, Any]], int]:
    total = 0.0
    contributions = []
    skipped_without_coordinates = 0
    seen_ids = set()
    for competitor in competitors:
        if (competitor.get("kind") in {"pending", "ac"}
                or competitor.get("access_scope") in {"brand_access_unconfirmed", "pending_review"}):
            continue
        comp_lat = _float_or_none(competitor.get("lat"))
        comp_lon = _float_or_none(competitor.get("lon"))
        if comp_lat is None or comp_lon is None:
            skipped_without_coordinates += 1
            continue

        distance = km_between(lat, lon, comp_lat, comp_lon)
        if distance > max_distance_km:
            continue

        station_id = str(competitor.get("station_id") or "").strip()
        if station_id:
            if station_id in seen_ids:
                continue
            seen_ids.add(station_id)
        guns = _parse_guns(competitor)
        compatible = _float_or_none(competitor.get("ccs2"))
        if compatible is not None and compatible > 0:
            guns = min(guns, int(compatible))
        reported_power = _reported_power_kw(competitor)
        max_kw = reported_power if reported_power is not None else 120.0
        status_mult = _competitor_status_multiplier(competitor.get("verification_status"))
        confidence_value = str(competitor.get("confidence") or "").strip()
        confidence_mult = _confidence_multiplier(confidence_value) if confidence_value else 1.0
        guns_factor = max(guns, 1) ** 0.55
        power_factor = max(0.45, min(max_kw / 120.0, 2.2)) ** 0.45
        radius = max(2.5, min(7.0, 2.0 + guns * 0.35 + max_kw / 140.0))
        weight = exp(-((distance / radius) ** 2))
        sessions = 9.0 * guns_factor * power_factor * status_mult * confidence_mult * weight
        if sessions <= 0.2:
            continue

        total += sessions
        contributions.append({
            "name": competitor.get("name") or competitor.get("station_id") or "Competitor",
            "network": competitor.get("network") or competitor.get("operator") or "unknown",
            "distance_km": round(distance, 2),
            "radius_km": round(radius, 1),
            "guns": guns,
            "max_kw": round(max_kw, 0),
            "power_is_assumed": reported_power is None,
            "competition_weight": round(sessions, 8),
            "sessions": round(sessions, 1),
            "verification_status": competitor.get("verification_status") or "unknown",
            "confidence": competitor.get("confidence") or "unknown",
            "confidence_multiplier": round(confidence_mult, 2),
        })

    contributions.sort(key=lambda item: item["sessions"], reverse=True)
    return round(total, 1), contributions, skipped_without_coordinates


def _spatial_location_type(
    top_pois: list[dict[str, Any]],
    top_business_areas: list[dict[str, Any]] | None = None,
    top_districts: list[dict[str, Any]] | None = None,
) -> str:
    # A district label, school or long-dwell venue is not an urban DC magnet.
    # Scan all evidence so adding small tenants cannot hide a real anchor.
    local_pois = [
        item for item in top_pois
        if _local_classification_evidence(item)
    ]
    if any(poi_rule(item.get("category")).role == "corridor" for item in local_pois):
        return "highway"
    destinations = [item for item in local_pois if poi_rule(item.get("category")).role == "destination"]
    if any(item.get("category") == "city_center" for item in local_pois) and any(
        poi_rule(item.get("category")).tier == "commercial" for item in destinations
    ):
        return "city_center"
    if destinations:
        return "destination"
    for item in sorted(
        top_business_areas or [],
        key=lambda entry: (
            _float_or_none(entry.get("distance_km"))
            if _float_or_none(entry.get("distance_km")) is not None
            else 999.0
        ),
    ):
        distance = _float_or_none(item.get("distance_km"))
        if distance is not None and distance <= 1.2 and item.get("area_type") == "periurban_connector":
            return "highway"
    for item in top_districts or []:
        distance = _float_or_none(item.get("distance_km"))
        if distance is not None and distance <= 1.0 and item.get("node_type") in {"transport_junction", "border_town"}:
            return "highway"
    return "suburban"


def _local_classification_evidence(item: dict[str, Any]) -> bool:
    distance = _float_or_none(item.get("distance_km"))
    radius = poi_rule(item.get("category")).radius_km
    return (not is_analysis_only_target_poi(item) and distance is not None
            and 0 <= distance <= min(1.5, radius)
            and str(item.get("public_access", "")).lower() not in {"false", "no", "private", "0"}
            and str(item.get("verification_status") or "").lower() not in {"planned", "closed", "inactive", "removed"})


def compose_area_demand(
    *,
    base_sessions_per_day: float,
    zone_score: float,
    business_area_score: float,
    poi_score: float,
    district_score: float,
    scenario: str = "base",
    mode: str = "urban",
    demand_share: float = 1.0,
) -> dict[str, float]:
    """Compose one explainable area-demand pipeline for all consumers.

    The inputs are area signals, not site revenue. This function intentionally
    stops before station capacity; the site layer applies capture and service
    capacity afterwards. Zone and business-area fields already carry the
    selected scenario pool, while POI/district fields use the scenario factor.
    """
    factor = SCENARIO_FACTORS.get(scenario, 1.0)
    raw_base_sessions = max(0.0, float(base_sessions_per_day)) * factor
    capturable_zone_sessions = max(0.0, float(zone_score)) * ZONE_CAPTURE_FACTOR
    capturable_business_area_sessions = max(0.0, float(business_area_score)) * BUSINESS_AREA_CAPTURE_FACTOR
    capturable_poi_sessions = max(0.0, float(poi_score)) * POI_CAPTURE_FACTOR * factor
    capturable_district_sessions = max(0.0, float(district_score)) * DISTRICT_NODE_CAPTURE_FACTOR * factor

    spatial_components = [
        capturable_zone_sessions,
        capturable_business_area_sessions,
        capturable_poi_sessions,
    ]
    primary_spatial = max(spatial_components, default=0.0)
    secondary_spatial = max(0.0, sum(spatial_components) - primary_spatial)
    spatial_boost = primary_spatial + secondary_spatial * SPATIAL_OVERLAP_SHARE
    supportive_context_sessions = (
        capturable_zone_sessions
        + capturable_business_area_sessions
        + capturable_poi_sessions
    )
    if mode in {"community", "district"}:
        spatial_boost += capturable_district_sessions
        supportive_context_sessions += capturable_district_sessions

    share = _clamp(float(demand_share), 0.0, 1.0)
    base_sessions = raw_base_sessions * share
    effective_spatial_boost = spatial_boost * share
    gross_area_demand_sessions = base_sessions + effective_spatial_boost
    return {
        "raw_base_sessions": round(raw_base_sessions, 1),
        "base_sessions": round(base_sessions, 1),
        "zone_boost_sessions": round(capturable_zone_sessions, 1),
        "business_area_boost_sessions": round(capturable_business_area_sessions, 1),
        "poi_boost_sessions": round(capturable_poi_sessions, 1),
        "district_boost_sessions": round(capturable_district_sessions, 1),
        "raw_spatial_boost_sessions": round(spatial_boost / max(share, 0.0001), 1) if share else 0.0,
        "spatial_boost_sessions": round(effective_spatial_boost, 1),
        "supportive_context_sessions": round(supportive_context_sessions, 1),
        "gross_area_demand_sessions": round(gross_area_demand_sessions, 1),
    }


def assess_surface_access(
    lat: float,
    lon: float,
    *,
    pois: list[dict[str, Any]],
    competitors: list[dict[str, Any]],
    zones: list[dict[str, Any]],
    business_areas: list[dict[str, Any]],
    zone_score: float,
    business_area_score: float,
    poi_field_score: float,
) -> dict[str, Any]:
    water = lookup_water_surface(lat, lon)
    if water["is_water"]:
        return {
            "status": "rejected",
            "surface_type": "water",
            "access_ok": False,
            "urban_eligible": False,
            "reason": water["reason"],
            "feature_name": water["feature_name"],
            "surface_warning": water["warning"],
            "nearest_access_anchor_km": None,
            "nearest_urban_anchor_km": None,
            "nearest_competitor_km": None,
            "nearest_zone_center_km": None,
        }

    building = lookup_building_surface(lat, lon)
    if building["is_building"]:
        return {
            "status": "rejected",
            "surface_type": "building",
            "access_ok": False,
            "urban_eligible": False,
            "reason": building["reason"],
            "feature_name": building["feature_name"],
            "surface_warning": building["warning"] or water["warning"],
            "nearest_access_anchor_km": None,
            "nearest_urban_anchor_km": None,
            "nearest_competitor_km": None,
            "nearest_zone_center_km": None,
        }

    access_anchor_km = _nearest_distance_km(
        lat,
        lon,
        pois,
        category_filter=ACCESS_SUPPORT_CATEGORIES,
    )
    urban_anchor_km = _nearest_distance_km(
        lat,
        lon,
        pois,
        category_filter=URBAN_SIGNAL_CATEGORIES,
    )
    competitor_km = _nearest_distance_km(lat, lon, competitors)
    zone_km = _nearest_distance_km(
        lat,
        lon,
        zones,
        lat_key="center_lat",
        lon_key="center_lon",
    )
    business_area_km = _nearest_distance_km(
        lat,
        lon,
        business_areas,
        lat_key="center_lat",
        lon_key="center_lon",
    )

    access_ok = any(
        value is not None and value <= threshold
        for value, threshold in (
            (access_anchor_km, SURFACE_REJECT_DISTANCE_KM),
            (competitor_km, SURFACE_LOW_RELEVANCE_DISTANCE_KM),
            (zone_km, ZONE_ACCESS_DISTANCE_KM),
            (business_area_km, SURFACE_REJECT_DISTANCE_KM),
        )
    )
    weak_context_present = any(
        value is not None and value <= LOW_RELEVANCE_CONTEXT_DISTANCE_KM
        for value in (urban_anchor_km, competitor_km, zone_km)
    ) or zone_score >= LOW_RELEVANCE_CONTEXT_SCORE or business_area_score >= LOW_RELEVANCE_CONTEXT_SCORE or poi_field_score >= LOW_RELEVANCE_CONTEXT_SCORE
    urban_eligible = (
        zone_score >= ZONE_URBAN_SCORE_THRESHOLD
        or business_area_score >= BUSINESS_AREA_URBAN_SCORE_THRESHOLD
        or poi_field_score >= POI_URBAN_SCORE_THRESHOLD
        or (urban_anchor_km is not None and urban_anchor_km <= SURFACE_LOW_RELEVANCE_DISTANCE_KM)
    )

    if not access_ok:
        if weak_context_present:
            return {
                "status": "low_relevance",
                "surface_type": "road_access_candidate",
                "access_ok": False,
                "urban_eligible": False,
                "reason": "Nearby city activity exists, but direct access signal is still weak at this point.",
                "feature_name": water["feature_name"] or building["feature_name"],
                "surface_warning": water["warning"] or building["warning"],
                "nearest_access_anchor_km": round(access_anchor_km, 2) if access_anchor_km is not None else None,
                "nearest_urban_anchor_km": round(urban_anchor_km, 2) if urban_anchor_km is not None else None,
                "nearest_competitor_km": round(competitor_km, 2) if competitor_km is not None else None,
                "nearest_zone_center_km": round(zone_km, 2) if zone_km is not None else None,
            }
        return {
            "status": "rejected",
            "surface_type": "isolated_land",
            "access_ok": False,
            "urban_eligible": False,
            "reason": "No nearby urban access anchor, corridor, or verified competitor.",
            "feature_name": water["feature_name"] or building["feature_name"],
            "surface_warning": water["warning"] or building["warning"],
            "nearest_access_anchor_km": round(access_anchor_km, 2) if access_anchor_km is not None else None,
            "nearest_urban_anchor_km": round(urban_anchor_km, 2) if urban_anchor_km is not None else None,
            "nearest_competitor_km": round(competitor_km, 2) if competitor_km is not None else None,
            "nearest_zone_center_km": round(zone_km, 2) if zone_km is not None else None,
        }

    if not urban_eligible:
        return {
            "status": "low_relevance",
            "surface_type": "road_access_candidate",
            "access_ok": True,
            "urban_eligible": False,
            "reason": "Road access looks plausible, but the point is still outside a strong urban demand cluster.",
            "feature_name": water["feature_name"] or building["feature_name"],
            "surface_warning": water["warning"] or building["warning"],
            "nearest_access_anchor_km": round(access_anchor_km, 2) if access_anchor_km is not None else None,
            "nearest_urban_anchor_km": round(urban_anchor_km, 2) if urban_anchor_km is not None else None,
            "nearest_competitor_km": round(competitor_km, 2) if competitor_km is not None else None,
            "nearest_zone_center_km": round(zone_km, 2) if zone_km is not None else None,
        }

    return {
        "status": "eligible",
        "surface_type": "urban_access_candidate",
        "access_ok": True,
        "urban_eligible": True,
        "reason": "Point is close enough to urban access anchors to run a demand estimate.",
        "feature_name": water["feature_name"] or building["feature_name"],
        "surface_warning": water["warning"] or building["warning"],
        "nearest_access_anchor_km": round(access_anchor_km, 2) if access_anchor_km is not None else None,
        "nearest_urban_anchor_km": round(urban_anchor_km, 2) if urban_anchor_km is not None else None,
        "nearest_competitor_km": round(competitor_km, 2) if competitor_km is not None else None,
        "nearest_zone_center_km": round(zone_km, 2) if zone_km is not None else None,
    }


def analyze_click_location(
    lat: float,
    lon: float,
    province: str,
    year: int = 2030,
    scenario: str = "base",
    mode: str = "urban",
    avg_kwh_per_session: float = 32.0,
    price_per_kwh: float = 6.8,
    method: str = "legacy",
    resolution_km: float = 1.0,
) -> dict[str, Any]:
    """Estimate click-point demand from base area demand plus POI and competitor fields."""
    from .area_engine import analyze_area_cell, use_pilot
    if use_pilot(province, method):
        return analyze_area_cell(lat, lon, province, year, scenario, mode, resolution_km)
    factor = SCENARIO_FACTORS.get(scenario, 1.0)
    mode = mode if mode in HEATMAP_MODES else "urban"
    pois = load_pois_for_province(province)
    competitors = load_competitors_for_province(province, include_nationwide_kml=False)
    zones = load_hot_zones_for_province(province)
    business_areas = load_business_areas_for_province(province)
    district_nodes = load_enriched_district_nodes(province)
    analysis_target_rows = _analysis_target_rows(lat, lon, pois)

    zone_score, zone_contributions = zone_influence_field(lat, lon, zones, scenario=scenario)
    business_area_score, business_area_contributions = business_area_field(
        lat,
        lon,
        business_areas,
        scenario=scenario,
    )
    poi_boost, poi_contributions = poi_attraction_field(lat, lon, pois)
    district_boost, district_contributions = district_node_field(lat, lon, district_nodes)
    competitor_penalty, competitor_contributions, skipped_competitors = competitor_penalty_field(
        lat,
        lon,
        competitors,
    )
    surface = assess_surface_access(
        lat,
        lon,
        pois=pois,
        competitors=competitors,
        zones=zones,
        business_areas=business_areas,
        zone_score=zone_score,
        business_area_score=business_area_score,
        poi_field_score=poi_boost,
    )
    location_type = _spatial_location_type(
        poi_contributions,
        business_area_contributions,
        district_contributions,
    )
    from .intercity import CORRIDOR_CAPTURE, estimate_stop, stop_traffic
    traffic = stop_traffic(province, poi_contributions)
    model = LocationDemandModel(province=province)
    if traffic:
        location_type = "highway"
        location_result = estimate_stop(model, lat, lon, year, traffic)
        if surface["status"] == "low_relevance":
            surface = dict(surface, surface_type="intercity_stop",
                           reason="Roadside stop. Confirm driveway access and travel direction.")
    else:
        location_result = model.estimate(lat, lon, year, location_type=location_type)
    validation_summary = station_calibration_summary()

    demand_share = 1.0
    if traffic:
        demand_share = CORRIDOR_CAPTURE
    elif surface["status"] == "low_relevance":
        demand_share = LOW_RELEVANCE_DEMAND_SHARE
    area_demand = compose_area_demand(
        base_sessions_per_day=location_result["charging_sessions_per_day"],
        zone_score=zone_score,
        business_area_score=business_area_score,
        poi_score=poi_boost,
        district_score=district_boost,
        scenario=scenario,
        mode=mode,
        demand_share=demand_share,
    )
    # Keep the broad, overlapping spatial signal for diagnostics only.  It is
    # deliberately not a sessions/day forecast because POI, zone and business
    # anchors can describe the same trip.  The reportable pre-competition
    # demand is calculated below from the capture-adjusted components.
    raw_context_signal = area_demand["raw_base_sessions"] + (zone_score * factor) + (business_area_score * factor) + (poi_boost * factor)
    if mode in {"community", "district"}:
        raw_context_signal += district_boost * factor
    if surface["status"] == "low_relevance":
        area_demand["base_sessions"] = min(area_demand["base_sessions"], LOW_RELEVANCE_MAX_SESSIONS)
        area_demand["gross_area_demand_sessions"] = min(
            area_demand["gross_area_demand_sessions"],
            LOW_RELEVANCE_MAX_SESSIONS + area_demand["spatial_boost_sessions"],
        )
    if traffic:
        # The cafe supports the stop assumption. Its visitors can be the same
        # travellers, so do not add them a second time as local repeat demand.
        area_demand["spatial_boost_sessions"] = max(
            0.0, area_demand["spatial_boost_sessions"] - area_demand["base_sessions"])
        area_demand["gross_area_demand_sessions"] = (
            area_demand["base_sessions"] + area_demand["spatial_boost_sessions"])
    positive_demand = area_demand["gross_area_demand_sessions"]
    effective_competitor_penalty = min(
        competitor_penalty,
        positive_demand * MAX_COMPETITOR_PENALTY_SHARE,
    )
    net_sessions = max(
        0.0,
        positive_demand - effective_competitor_penalty,
    )
    if surface["status"] == "low_relevance":
        net_sessions = min(net_sessions, LOW_RELEVANCE_MAX_SESSIONS)
    if surface["status"] == "rejected":
        net_sessions = 0.0

    confidence = "medium"
    warnings = []
    if not pois:
        confidence = "low"
        warnings.append("No POI seed file found for this province.")
    if not zones:
        warnings.append("No hot-zone seed file found for this province.")
    if not business_areas:
        warnings.append("No business-area seed file found for this province.")
    if mode in {"community", "district"} and not district_nodes:
        warnings.append("No district-node seed file found for this province.")
    if skipped_competitors:
        warnings.append(f"{skipped_competitors} competitor rows skipped because coordinates are missing.")
    if len(competitor_contributions) == 0:
        warnings.append("No coordinate-verified competitor within radius; penalty may be understated.")
    if len(poi_contributions) == 0:
        warnings.append("No strong POI within radius; demand relies mostly on base area model.")
    if surface.get("surface_warning"):
        warnings.append(surface["surface_warning"])
    if not validation_summary.get("has_loo_metrics", False):
        warnings.append(
            "Station demand calibration has no out-of-sample validation; treat demand as screening only."
        )
    if surface["status"] != "eligible":
        warnings.append(surface["reason"])
    if (poi_contributions or zone_contributions) and competitor_contributions:
        confidence = "medium_high"
    if surface["status"] == "rejected":
        confidence = "low"

    net_sessions_rounded = round(net_sessions, 1)

    return {
        "lat": lat,
        "lon": lon,
        "province": province,
        "year": year,
        "scenario": scenario,
        "mode": mode,
        "location_type": location_type,
        **({"corridor": location_result["corridor"]} if traffic else {}),
        "aadt_used": location_result["aadt_used"],
        "aadt_source": location_result.get("aadt_source", "unknown"),
        "fleet_ev_share_pct": location_result["fleet_ev_share_pct"],
        "charge_probability_pct": location_result["charge_probability_pct"],
        "raw_base_sessions": area_demand["raw_base_sessions"],
        "base_sessions": area_demand["base_sessions"],
        "raw_context_signal_sessions": round(raw_context_signal, 1),
        # This is intentionally the value immediately before the competitor
        # deduction, so pre-competition demand - competitor penalty = net
        # demand in every consumer-facing table.
        "gross_area_demand_sessions": round(positive_demand, 1),
        "raw_zone_score": round(zone_score, 1),
        "zone_boost_sessions": area_demand["zone_boost_sessions"],
        "raw_business_area_score": round(business_area_score, 1),
        "business_area_boost_sessions": area_demand["business_area_boost_sessions"],
        "raw_poi_field_sessions": round(poi_boost * factor, 1),
        "poi_boost_sessions": area_demand["poi_boost_sessions"],
        "raw_district_field_sessions": round(district_boost * factor, 1),
        "district_boost_sessions": area_demand["district_boost_sessions"],
        "raw_spatial_boost_sessions": area_demand["raw_spatial_boost_sessions"],
        "spatial_boost_sessions": area_demand["spatial_boost_sessions"],
        "raw_competitor_penalty_sessions": round(competitor_penalty, 1),
        "competitor_penalty_sessions": round(effective_competitor_penalty, 1),
        "net_sessions_per_day": net_sessions_rounded,
        "daily_kwh": round(net_sessions_rounded * avg_kwh_per_session, 1),
        "daily_revenue": round(net_sessions_rounded * avg_kwh_per_session * price_per_kwh, 0),
        "avg_kwh_per_session": avg_kwh_per_session,
        "price_per_kwh": price_per_kwh,
        # Keep the selected pin visible for explainability, but append it only
        # after demand POIs and mark it with zero demand contribution.
        "top_pois": (poi_contributions + analysis_target_rows)[:5],
        "analysis_pins": analysis_target_rows[:5],
        "top_zones": zone_contributions[:5],
        "top_business_areas": business_area_contributions[:5],
        "top_districts": district_contributions[:5],
        "top_competitors": competitor_contributions[:5],
        "competition_weights": competitor_contributions,
        "zone_count": len(zone_contributions),
        "business_area_count": len(business_area_contributions),
        "poi_count": len(poi_contributions),
        "district_count": len(district_contributions),
        "competitor_count": len(competitor_contributions),
        "skipped_competitors_without_coordinates": skipped_competitors,
        "surface_type": surface["surface_type"],
        "access_ok": surface["access_ok"],
        "urban_eligible": surface["urban_eligible"],
        "eligibility_status": surface["status"],
        "eligibility_reason": surface["reason"],
        "surface_feature_name": surface.get("feature_name"),
        "nearest_access_anchor_km": surface["nearest_access_anchor_km"],
        "nearest_urban_anchor_km": surface["nearest_urban_anchor_km"],
        "nearest_competitor_km": surface["nearest_competitor_km"],
        "nearest_zone_center_km": surface["nearest_zone_center_km"],
        "confidence": confidence,
        "warnings": warnings,
        "validation_summary": validation_summary,
        **({
            "estimate_available": True,
            "forecast_available": False,
            "estimate_semantics": "legacy_spatial_diagnostic_not_site_forecast",
            "validation_status": "not_validated_for_station_forecasting",
            "data_confidence": confidence,
            "confidence": "not_validated",
            "site_estimate_endpoint": "/api/charging-demand/site-preview",
        } if use_pilot(province, "auto") else {}),
    }
