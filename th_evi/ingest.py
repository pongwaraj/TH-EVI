"""Ingest reference CSV data into reference DB tables with upsert.

Usage:
    python -m th_evi.ingest
    python -m th_evi.ingest --province khon_kaen
    python -m th_evi.ingest --province chiang_mai --sync-reference --publish
"""

from __future__ import annotations

import argparse
import csv
from datetime import datetime
from functools import lru_cache
from pathlib import Path

import pandas as pd

from .db import (
    AADTSegment,
    BusinessAreaReference,
    ChargerCompetitor,
    DLTProvinceFleetSnapshot,
    DistrictNodeReference,
    DistrictPopulation,
    HeatmapExclusionReference,
    HotZoneReference,
    POIReference,
    ProvinceIngestionRun,
    ReferenceSource,
    get_session_factory,
)

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

PROVINCE_SLUGS = [
    "chiang_mai",
    "chiang_rai",
    "lampang",
    "lamphun",
    "nan",
    "phayao",
    "phrae",
    "khon_kaen",
    "udon_thani",
    "ubon_ratchathani",
    "nong_khai",
    "mae_hong_son",
    "samut_prakan",
    "rayong",
    "nakhon_ratchasima",
    "nakhon_nayok",
    "phitsanulok",
    "phuket",
    "chon_buri",
    "chai_nat",
    "uthai_thani",
    "si_sa_ket",
    "chanthaburi",
]

SLUG_TO_NAME = {
    "chiang_mai": "Chiang Mai",
    "chiang_rai": "Chiang Rai",
    "lampang": "Lampang",
    "lamphun": "Lamphun",
    "nan": "Nan",
    "phayao": "Phayao",
    "phrae": "Phrae",
    "khon_kaen": "Khon Kaen",
    "udon_thani": "Udon Thani",
    "ubon_ratchathani": "Ubon Ratchathani",
    "nong_khai": "Nong Khai",
    "mae_hong_son": "Mae Hong Son",
    "samut_prakan": "Samut Prakan",
    "rayong": "Rayong",
    "nakhon_ratchasima": "Nakhon Ratchasima",
    "nakhon_nayok": "Nakhon Nayok",
    "phitsanulok": "Phitsanulok",
    "phuket": "Phuket",
    "chon_buri": "Chon Buri",
    "chai_nat": "Chai Nat",
    "uthai_thani": "Uthai Thani",
    "si_sa_ket": "Si Sa Ket",
    "chanthaburi": "Chanthaburi",
}


def _normalized_text(*parts: str | None) -> str:
    return " ".join(str(part or "").strip().lower() for part in parts if str(part or "").strip())


def _confidence_rank(value: str | None) -> int:
    ranks = {
        "unknown": 0,
        "low": 1,
        "low_medium": 2,
        "medium": 3,
        "medium_high": 4,
        "high": 5,
    }
    return ranks.get(str(value or "").strip().lower(), 3)


def _downgrade_confidence(current: str | None, floor: str = "low") -> str:
    current_value = str(current or "").strip().lower() or "medium"
    return floor if _confidence_rank(current_value) > _confidence_rank(floor) else current_value


def _int_or_none(val: str | None) -> int | None:
    if val is None:
        return None
    cleaned = str(val).strip()
    if not cleaned:
        return None
    try:
        return int(cleaned.replace(",", ""))
    except (ValueError, TypeError):
        return None


def _float_or_none(val: str | None) -> float | None:
    if val is None:
        return None
    cleaned = str(val).strip()
    if not cleaned:
        return None
    try:
        return float(cleaned.replace(",", ""))
    except (ValueError, TypeError):
        return None


def _thai_province_name(english_name: str) -> str:
    mapping = {
        "Chiang Mai": "เชียงใหม่",
        "Chiang Rai": "เชียงราย",
        "Lampang": "ลำปาง",
        "Lamphun": "ลำพูน",
        "Nan": "น่าน",
        "Phayao": "พะเยา",
        "Phrae": "แพร่",
        "Khon Kaen": "ขอนแก่น",
        "Udon Thani": "อุดรธานี",
    "Ubon Ratchathani": "อุบลราชธานี",
    "Nong Khai": "หนองคาย",
        "Mae Hong Son": "แม่ฮ่องสอน",
        "Samut Prakan": "สมุทรปราการ",
        "Rayong": "ระยอง",
        "Nakhon Ratchasima": "นครราชสีมา",
        "Nakhon Nayok": "นครนายก",
        "Chon Buri": "ชลบุรี",
        "Si Sa Ket": "ศรีสะเกษ",
        "Chanthaburi": "จันทบุรี",
    }
    return mapping.get(english_name, english_name)


def _first_existing_path(*candidates: Path) -> Path | None:
    for path in candidates:
        if path.exists():
            return path
    return None


def _existing_paths(*candidates: Path) -> list[Path]:
    return [path for path in candidates if path.exists()]


def _resolve_source_id(
    source_map: dict[str, int],
    *,
    source_text: str | None = None,
    source_type: str | None = None,
    source_url: str | None = None,
) -> int | None:
    text = _normalized_text(source_text, source_type, source_url)
    if not text:
        return source_map.get("seed_estimate")
    if "openstreetmap" in text or "data/osm" in text or text == "osm":
        return source_map.get("OpenStreetMap")
    if "aadt_2568" in text:
        return source_map.get("DOH aadt_2568")
    if "doh" in text or "aadt_2566" in text:
        return source_map.get("DOH aadt_2566")
    if "dopa" in text or "adm2" in text or "stat.bora" in text:
        return source_map.get("DOPA tha_pop_adm2_2023")
    if any(token in text for token in ("official", "directory", "website", "public", "news", "web")):
        return source_map.get("Public facts / verified web")
    if "seed_estimate" in text or "seed_needs_verification" in text or "operator_app_verification_needed" in text:
        return source_map.get("seed_estimate")
    return source_map.get("seed_estimate")


@lru_cache(maxsize=1)
def _official_aadt_keys() -> set[tuple[str, str, str, int]]:
    keys = set()
    for path in (DATA_DIR / "aadt_2566.csv", DATA_DIR / "aadt_2568.csv"):
        if not path.exists():
            continue
        df = pd.read_csv(path)
        route_col, km_col, total_col, prov_col = df.columns[0], df.columns[3], df.columns[14], df.columns[-1]
        for _, row in df.iterrows():
            route = str(row[route_col]).strip()
            km = str(row[km_col]).strip()
            province = str(row[prov_col]).strip()
            try:
                aadt = int(row[total_col])
            except (TypeError, ValueError):
                continue
            keys.add((province, route, km, aadt))
    return keys


def seed_reference_sources(session) -> dict[str, int]:
    """Insert known reference sources and return {source_name: id}."""
    sources = [
        {
            "source_name": "DOH aadt_2566",
            "source_type": "official",
            "source_url": "https://bmm.doh.go.th",
            "confidence": "high",
            "notes": "Department of Highways annual AADT report BE 2566.",
        },
        {
            "source_name": "DOH aadt_2568",
            "source_type": "official",
            "source_url": "https://datagov.mot.go.th/dataset/traf62",
            "confidence": "high",
            "notes": "Department of Highways annual AADT report BE 2568 (2025), published by MOT Data Catalog.",
        },
        {
            "source_name": "DOPA tha_pop_adm2_2023",
            "source_type": "official",
            "source_url": "https://stat.bora.dopa.go.th",
            "confidence": "high",
            "notes": "DOPA official ADM2 population statistics BE 2566.",
        },
        {
            "source_name": "DLT fuel30Sep26_W.xlsx",
            "source_type": "official",
            "source_url": "https://web.dlt.go.th/statistics/load_file_select_new_car.php?t=3&data_file=1302",
            "confidence": "high",
            "notes": "Cumulative vehicle registration fleet by province as of 30 September 2026; normalized DLT extract.",
        },
        {
            "source_name": "DLT fuel31Oct26_W.xlsx",
            "source_type": "official",
            "source_url": "https://web.dlt.go.th/statistics/load_file_select_new_car.php?t=3&data_file=1340",
            "confidence": "high",
            "notes": "Cumulative vehicle registration fleet by province as of 31 October 2026; normalized DLT extract.",
        },
        {
            "source_name": "DLT fuel30Nov26_W.xlsx",
            "source_type": "official",
            "source_url": "https://web.dlt.go.th/statistics/load_file_select_new_car.php?t=3&data_file=1350",
            "confidence": "high",
            "notes": "Cumulative fleet at 30 November 2026, selected provinces only.",
        },
        {
            "source_name": "OpenStreetMap",
            "source_type": "map",
            "confidence": "medium_high",
            "notes": "OSM POI and amenity data for demand anchors.",
        },
        {
            "source_name": "Public facts / verified web",
            "source_type": "official",
            "confidence": "medium_high",
            "notes": "Publicly available information from official or verified websites.",
        },
        {
            "source_name": "seed_estimate",
            "source_type": "map",
            "confidence": "low",
            "notes": "Seed estimate; needs field or operator-app verification.",
        },
    ]
    name_to_id: dict[str, int] = {}
    for src in sources:
        existing = session.query(ReferenceSource).filter_by(source_name=src["source_name"]).first()
        if existing:
            name_to_id[src["source_name"]] = existing.id
            continue
        obj = ReferenceSource(**src)
        session.add(obj)
        session.flush()
        name_to_id[src["source_name"]] = obj.id
    return name_to_id


def ingest_dlt_province_fleet(session, source_map: dict[str, int]) -> dict[str, int | str]:
    """Upsert the newest observation per province and segment, including partial releases."""
    snapshots = (
        ("2569-11", "evhub_dlt_fleet_2569_11.csv", "DLT fuel30Nov26_W.xlsx", "https://web.dlt.go.th/statistics/load_file_select_new_car.php?t=3&data_file=1350", "30 November 2026"),
        ("2569-10", "evhub_dlt_fleet_2569_10.csv", "DLT fuel31Oct26_W.xlsx", "https://web.dlt.go.th/statistics/load_file_select_new_car.php?t=3&data_file=1340", "31 October 2026"),
        ("2569-09", "evhub_dlt_fleet_2569_09.csv", "DLT fuel30Sep26_W.xlsx", "https://web.dlt.go.th/statistics/load_file_select_new_car.php?t=3&data_file=1302", "30 September 2026"),
    )
    available = [item for item in snapshots if (DATA_DIR / item[1]).exists()]
    if not available:
        raise FileNotFoundError("No supported DLT fleet snapshot found")
    seen = set()
    counts = [_upsert_fleet_snapshot(session, source_map, item, seen) for item in available]
    return {"source_month": available[0][0], "processed_rows": sum(n for n, _ in counts),
            "new_rows": sum(n for _, n in counts)}


def _upsert_fleet_snapshot(session, source_map, selected, seen):
    source_month, filename, source_name, source_url, date_label = selected
    csv_path = DATA_DIR / filename
    if not csv_path.exists():
        raise FileNotFoundError(f"DLT fleet snapshot not found: {csv_path}")

    source_id = source_map.get(source_name)
    processed = 0
    created = 0
    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            if row["source_month"].strip() != source_month:
                raise ValueError(f"DLT source month mismatch in {csv_path}")
            identity = (row["province"].strip(), row["vehicle_segment"].strip())
            if identity in seen:
                continue
            seen.add(identity)
            key = {
                "province": row["province"].strip(),
                "source_month": row["source_month"].strip(),
                "vehicle_segment": row["vehicle_segment"].strip(),
            }
            record = session.query(DLTProvinceFleetSnapshot).filter_by(**key).one_or_none()
            if record is None:
                record = DLTProvinceFleetSnapshot(**key)
                session.add(record)
                created += 1
            record.source_year_be = int(row["source_year_be"])
            record.total_vehicles = int(row["total_vehicles"])
            for field in (
                "gasoline", "diesel", "bev", "hev_gasoline", "hev_diesel", "phev_gasoline", "phev_diesel",
            ):
                setattr(record, field, int(row.get(field) or 0))
            record.bev_share = _float_or_none(row.get("bev_share"))
            record.source_project = row.get("source_project")
            record.source_file = row.get("source_file")
            record.source_id = source_id
            record.source_url = source_url
            record.source_scope = (
                "Official cumulative vehicle registration by province; all_vehicle_law and "
                "ror1_passenger_car are separate segments and must not be added together."
            )
            record.notes = f"Snapshot date: {date_label}. BEV/PHEV totals are registration stock, not charging demand."
            processed += 1

    return processed, created


def ingest_district_population(session, source_map: dict[str, int]) -> int:
    """Upsert district population from tha_pop_adm2_2023.csv."""
    csv_path = DATA_DIR / "tha_pop_adm2_2023.csv"
    if not csv_path.exists():
        print(f"  SKIP district_population - {csv_path.name} not found")
        return 0
    df = pd.read_csv(csv_path)
    source_id = source_map.get("DOPA tha_pop_adm2_2023")
    count = 0
    for _, row in df.iterrows():
        province = str(row.get("ADM1_EN", "")).strip()
        district_en = str(row.get("ADM2_EN", "")).strip()
        population = _int_or_none(str(row.get("T_TL", "0")))
        male_pop = _int_or_none(str(row.get("M_TL")))
        female_pop = _int_or_none(str(row.get("F_TL")))
        year_be = _int_or_none(str(row.get("year", "2566"))) or 2566
        if not province or not district_en:
            continue
        existing = session.query(DistrictPopulation).filter_by(
            province=province,
            district_name_en=district_en,
            year_be=year_be,
        ).first()
        if existing:
            existing.population = population or 0
            existing.male_population = male_pop
            existing.female_population = female_pop
            existing.source_id = source_id
            existing.confidence = "high"
        else:
            session.add(
                DistrictPopulation(
                    province=province,
                    district_name_en=district_en,
                    year_be=year_be,
                    population=population or 0,
                    male_population=male_pop,
                    female_population=female_pop,
                    source_id=source_id,
                    confidence="high",
                )
            )
            count += 1
    session.flush()
    total = session.query(DistrictPopulation).count()
    print(f"  district_population: {count} new, {total} total")
    return count


def ingest_aadt_segments(session, source_map: dict[str, int], slug: str) -> dict[str, int]:
    """Upsert AADT segments from aadt_<slug>_seed.csv."""
    csv_path = DATA_DIR / f"aadt_{slug}_seed.csv"
    if not csv_path.exists():
        print(f"  SKIP aadt_segments - {csv_path.name} not found")
        return {"new_rows": 0, "processed_rows": 0, "crosscheck_failures": 0, "file_found": 0}

    official_source_ids = {
        source_id
        for source_id in (source_map.get("DOH aadt_2566"), source_map.get("DOH aadt_2568"))
        if source_id is not None
    }
    fallback_source_id = source_map.get("seed_estimate")
    official_keys = _official_aadt_keys()
    count = 0
    processed = 0
    crosscheck_failures = 0

    with open(csv_path, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            province = str(row.get("province", "")).strip()
            route = str(row.get("route", "")).strip()
            name = str(row.get("name", "")).strip()
            year_be = _int_or_none(row.get("year_be")) or 2566
            aadt = _int_or_none(row.get("aadt")) or 0
            hv_pct = _float_or_none(row.get("heavy_vehicle_pct"))
            km = str(row.get("km", "")).strip()
            confidence = str(row.get("source_confidence") or row.get("confidence") or "medium").strip()
            source_id = _resolve_source_id(source_map, source_text=str(row.get("source", "")).strip()) or fallback_source_id
            notes = str(row.get("notes", "")).strip() or None
            processed += 1

            if source_id in official_source_ids:
                official_key = (_thai_province_name(province), route, km, aadt)
                if official_key not in official_keys:
                    source_id = fallback_source_id
                    confidence = _downgrade_confidence(confidence, "low")
                    prefix = "Official DOH cross-check failed; downgraded during ingest."
                    notes = f"{prefix} {notes}".strip() if notes else prefix
                    crosscheck_failures += 1

            existing = session.query(AADTSegment).filter_by(
                province=province,
                route_number=route,
                segment_name=name,
                km_start=km,
                year_be=year_be,
            ).first()
            if existing:
                existing.aadt = aadt
                existing.heavy_vehicle_share_pct = hv_pct
                existing.source_id = source_id
                existing.confidence = confidence
                existing.notes = notes
            else:
                session.add(
                    AADTSegment(
                        province=province,
                        route_number=route,
                        segment_name=name,
                        km_start=km,
                        aadt=aadt,
                        heavy_vehicle_share_pct=hv_pct,
                        year_be=year_be,
                        source_id=source_id,
                        confidence=confidence,
                        notes=notes,
                    )
                )
                count += 1

    session.flush()
    total = session.query(AADTSegment).filter_by(province=SLUG_TO_NAME.get(slug, slug)).count()
    print(f"  aadt_segments: {count} new, {total} total for {slug}")
    return {
        "new_rows": count,
        "processed_rows": processed,
        "crosscheck_failures": crosscheck_failures,
        "file_found": 1,
    }


def ingest_poi_reference(session, source_map: dict[str, int], slug: str) -> dict[str, int]:
    """Upsert POI from poi_<slug>_seed.csv."""
    csv_path = _first_existing_path(
        DATA_DIR / f"poi_{slug}_seed.csv",
        DATA_DIR / f"poi_{slug}_city_seed.csv",
    )
    if csv_path is None:
        print(f"  SKIP poi_reference - poi_{slug}_seed.csv not found")
        return {"new_rows": 0, "processed_rows": 0, "file_found": 0}

    fallback_source = source_map.get("seed_estimate")
    count = 0
    processed = 0

    with open(csv_path, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            poi_id = str(row.get("poi_id", "")).strip()
            province = str(row.get("province", "")).strip() or SLUG_TO_NAME.get(slug, slug)
            name = str(row.get("name", "")).strip()
            category = str(row.get("category", "")).strip()
            lat = _float_or_none(row.get("lat"))
            lon = _float_or_none(row.get("lon"))
            confidence = str(row.get("confidence", "medium")).strip()
            if not poi_id or not name or lat is None or lon is None:
                continue
            processed += 1
            source_id = _resolve_source_id(
                source_map,
                source_text=str(row.get("source", "")).strip(),
                source_type=str(row.get("source_type", "")).strip(),
                source_url=str(row.get("source_url", "")).strip(),
            ) or fallback_source
            payload = {
                "district": str(row.get("district", "")).strip() or None,
                "name": name,
                "category": category,
                "lat": lat,
                "lon": lon,
                "demand_role": str(row.get("demand_role", "")).strip() or None,
                "radius_km": _float_or_none(row.get("radius_km")),
                "weight": _float_or_none(row.get("weight")),
                "source_id": source_id,
                "source_url": str(row.get("source_url", "")).strip() or None,
                "verification_status": str(row.get("verification_status", "seed_needs_verification")).strip(),
                "verification_note": (
                    str(row.get("verification_note", "")).strip()
                    or str(row.get("notes", "")).strip()
                    or None
                ),
                "confidence": confidence,
                "notes": str(row.get("notes", "")).strip() or None,
                "updated_by": "ingest",
                "active": str(row.get("active", "true")).strip().lower() not in {"0", "false", "no"},
            }
            existing = session.query(POIReference).filter_by(province=province, poi_id=poi_id).first()
            if existing:
                for key, value in payload.items():
                    setattr(existing, key, value)
            else:
                session.add(POIReference(poi_id=poi_id, province=province, **payload))
                count += 1

    session.flush()
    total = session.query(POIReference).filter_by(province=SLUG_TO_NAME.get(slug, slug)).count()
    print(f"  poi_reference: {count} new, {total} total for {slug}")
    return {"new_rows": count, "processed_rows": processed, "file_found": 1}


def ingest_competitors(session, source_map: dict[str, int], slug: str) -> dict[str, int]:
    """Upsert competitors from competitors_<slug>_seed.csv."""
    csv_paths = _existing_paths(
        DATA_DIR / f"competitors_{slug}_seed.csv",
        DATA_DIR / f"competitors_{slug}_detailed.csv",
        DATA_DIR / f"competitors_{slug}_google_verified.csv",
    )
    if not csv_paths:
        print(f"  SKIP charger_competitors - competitors_{slug}_seed.csv not found")
        return {"new_rows": 0, "processed_rows": 0, "file_found": 0}

    fallback_source = source_map.get("seed_estimate")
    count = 0
    processed = 0

    for csv_path in csv_paths:
        with open(csv_path, encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                station_id = str(row.get("station_id", "")).strip()
                province = str(row.get("province", "")).strip() or SLUG_TO_NAME.get(slug, slug)
                name = str(row.get("name", "")).strip()
                lat = _float_or_none(row.get("lat"))
                lon = _float_or_none(row.get("lon"))
                verification = str(row.get("verification_status", "seed_needs_verification")).strip()
                confidence = str(row.get("confidence", "low")).strip()
                if not station_id or not name or lat is None or lon is None:
                    continue
                processed += 1
                source_id = _resolve_source_id(
                    source_map,
                    source_text=str(row.get("source", "")).strip(),
                    source_type=str(row.get("source_type", "")).strip(),
                    source_url=str(row.get("source_url", "")).strip(),
                ) or fallback_source
                district = str(row.get("district", "")).strip() or None
                network = str(row.get("network", "")).strip() or None
                operator = str(row.get("operator", "")).strip() or None
                open_hours = str(row.get("opening_hours", "")).strip() or None
                plug_count = _int_or_none(row.get("plug_count"))
                gun_count = _int_or_none(row.get("guns")) or _int_or_none(row.get("gun_count"))
                max_kw = _float_or_none(row.get("max_kw"))
                total_site_kw = _float_or_none(row.get("total_site_kw"))
                connector_summary = str(row.get("connector_summary") or "").strip() or None
                power_summary = str(row.get("power_summary") or "").strip() or None
                existing = session.query(ChargerCompetitor).filter_by(province=province, station_id=station_id).first()
                if existing:
                    existing.name = name
                    existing.lat = lat
                    existing.lon = lon
                    existing.district = district
                    existing.network = network
                    existing.operator = operator
                    existing.open_hours = open_hours
                    existing.plug_count = plug_count
                    existing.gun_count = gun_count
                    existing.max_kw = max_kw
                    if total_site_kw is not None:
                        existing.total_site_kw = total_site_kw
                    existing.connector_summary = connector_summary or existing.connector_summary
                    existing.power_summary = power_summary or existing.power_summary
                    existing.verification_status = verification
                    existing.confidence = confidence
                    existing.source_id = source_id
                    existing.notes = str(row.get("notes", "")).strip() or existing.notes
                    existing.source_url = str(row.get("source_url", "")).strip() or None
                    existing.verification_note = (
                        str(row.get("verification_note", "")).strip()
                        or str(row.get("notes", "")).strip()
                        or None
                    )
                    existing.updated_by = "ingest"
                    existing.active = str(row.get("active", "true")).strip().lower() not in {"0", "false", "no"}
                else:
                    session.add(
                        ChargerCompetitor(
                            station_id=station_id,
                            province=province,
                            district=district,
                            name=name,
                            network=network,
                            operator=operator,
                            lat=lat,
                            lon=lon,
                            plug_count=plug_count,
                            gun_count=gun_count,
                            max_kw=max_kw,
                            total_site_kw=total_site_kw,
                            connector_summary=connector_summary,
                            power_summary=power_summary,
                            open_hours=open_hours,
                            verification_status=verification,
                            confidence=confidence,
                            source_id=source_id,
                            source_url=str(row.get("source_url", "")).strip() or None,
                            verification_note=(
                                str(row.get("verification_note", "")).strip()
                                or str(row.get("notes", "")).strip()
                                or None
                            ),
                            notes=str(row.get("notes", "")).strip() or None,
                            updated_by="ingest",
                            active=str(row.get("active", "true")).strip().lower() not in {"0", "false", "no"},
                        )
                    )
                    count += 1

    session.flush()
    total = session.query(ChargerCompetitor).filter_by(province=SLUG_TO_NAME.get(slug, slug)).count()
    print(f"  charger_competitors: {count} new, {total} total for {slug}")
    return {"new_rows": count, "processed_rows": processed, "file_found": 1}


def ingest_business_areas(session, source_map: dict[str, int], slug: str) -> dict[str, int]:
    """Upsert business areas from business_areas_<slug>.csv."""
    csv_path = DATA_DIR / f"business_areas_{slug}.csv"
    if not csv_path.exists():
        print(f"  SKIP business_area_reference - {csv_path.name} not found")
        return {"new_rows": 0, "processed_rows": 0, "file_found": 0}

    fallback_source = source_map.get("seed_estimate")
    count = 0
    processed = 0

    with open(csv_path, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            business_area_id = str(row.get("business_area_id", "")).strip()
            province = str(row.get("province", "")).strip() or SLUG_TO_NAME.get(slug, slug)
            name = str(row.get("name", "")).strip()
            center_lat = _float_or_none(row.get("center_lat"))
            center_lon = _float_or_none(row.get("center_lon"))
            radius_km = _float_or_none(row.get("radius_km"))
            if not business_area_id or not name or center_lat is None or center_lon is None or radius_km is None:
                continue
            processed += 1
            source_id = _resolve_source_id(
                source_map,
                source_text=str(row.get("source", "")).strip(),
                source_type=str(row.get("source_type", "")).strip(),
                source_url=str(row.get("source_url", "")).strip(),
            ) or fallback_source
            existing = session.query(BusinessAreaReference).filter_by(
                province=province,
                business_area_id=business_area_id,
            ).first()
            payload = {
                "name": name,
                "area_type": str(row.get("area_type", "urban_fringe")).strip() or "urban_fringe",
                "center_lat": center_lat,
                "center_lon": center_lon,
                "radius_km": radius_km,
                "demand_pool_conservative": _float_or_none(row.get("demand_pool_conservative")),
                "demand_pool_base": _float_or_none(row.get("demand_pool_base")),
                "demand_pool_upside": _float_or_none(row.get("demand_pool_upside")),
                "location_type": str(row.get("location_type", "")).strip() or None,
                "source_id": source_id,
                "source_url": str(row.get("source_url", "")).strip() or None,
                "verification_note": (
                    str(row.get("verification_note", "")).strip()
                    or str(row.get("notes", "")).strip()
                    or None
                ),
                "confidence": str(row.get("confidence", "medium")).strip(),
                "notes": str(row.get("notes", "")).strip() or None,
                "last_verified_date": str(row.get("last_verified_date", "")).strip() or None,
                "updated_by": "ingest",
                "active": str(row.get("active", "true")).strip().lower() not in {"0", "false", "no"},
            }
            if existing:
                for key, value in payload.items():
                    setattr(existing, key, value)
            else:
                session.add(
                    BusinessAreaReference(
                        business_area_id=business_area_id,
                        province=province,
                        **payload,
                    )
                )
                count += 1

    session.flush()
    total = session.query(BusinessAreaReference).filter_by(province=SLUG_TO_NAME.get(slug, slug)).count()
    print(f"  business_area_reference: {count} new, {total} total for {slug}")
    return {"new_rows": count, "processed_rows": processed, "file_found": 1}


def ingest_heatmap_exclusions(session, source_map: dict[str, int], slug: str) -> dict[str, int]:
    """Upsert exclusions from heatmap_exclusions_<slug>.csv."""
    csv_path = DATA_DIR / f"heatmap_exclusions_{slug}.csv"
    if not csv_path.exists():
        print(f"  SKIP heatmap_exclusion_reference - {csv_path.name} not found")
        return {"new_rows": 0, "processed_rows": 0, "file_found": 0}

    fallback_source = source_map.get("seed_estimate")
    count = 0
    processed = 0

    with open(csv_path, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            exclusion_id = str(row.get("exclusion_id", "")).strip()
            province = str(row.get("province", "")).strip() or SLUG_TO_NAME.get(slug, slug)
            name = str(row.get("name", "")).strip()
            center_lat = _float_or_none(row.get("center_lat"))
            center_lon = _float_or_none(row.get("center_lon"))
            radius_km = _float_or_none(row.get("radius_km"))
            if not exclusion_id or not name or center_lat is None or center_lon is None or radius_km is None:
                continue
            processed += 1
            source_id = _resolve_source_id(
                source_map,
                source_text=str(row.get("source", "")).strip(),
                source_type=str(row.get("source_type", "")).strip(),
                source_url=str(row.get("source_url", "")).strip(),
            ) or fallback_source
            existing = session.query(HeatmapExclusionReference).filter_by(
                province=province,
                exclusion_id=exclusion_id,
            ).first()
            payload = {
                "name": name,
                "center_lat": center_lat,
                "center_lon": center_lon,
                "radius_km": radius_km,
                "exclusion_type": str(row.get("exclusion_type", "")).strip() or None,
                "source_id": source_id,
                "source_url": str(row.get("source_url", "")).strip() or None,
                "verification_note": (
                    str(row.get("verification_note", "")).strip()
                    or str(row.get("reason", "")).strip()
                    or None
                ),
                "confidence": str(row.get("confidence", "medium")).strip(),
                "reason": str(row.get("reason", "")).strip() or None,
                "last_verified_date": str(row.get("last_verified_date", "")).strip() or None,
                "updated_by": "ingest",
                "active": str(row.get("active", "true")).strip().lower() not in {"0", "false", "no"},
            }
            if existing:
                for key, value in payload.items():
                    setattr(existing, key, value)
            else:
                session.add(
                    HeatmapExclusionReference(
                        exclusion_id=exclusion_id,
                        province=province,
                        **payload,
                    )
                )
                count += 1

    session.flush()
    total = session.query(HeatmapExclusionReference).filter_by(province=SLUG_TO_NAME.get(slug, slug)).count()
    print(f"  heatmap_exclusion_reference: {count} new, {total} total for {slug}")
    return {"new_rows": count, "processed_rows": processed, "file_found": 1}


def ingest_hot_zones(session, source_map: dict[str, int], slug: str) -> dict[str, int]:
    """Upsert hot zones from hot_zones_<slug>.csv."""
    csv_path = DATA_DIR / f"hot_zones_{slug}.csv"
    if not csv_path.exists():
        print(f"  SKIP hot_zone_reference - {csv_path.name} not found")
        return {"new_rows": 0, "processed_rows": 0, "file_found": 0}

    fallback_source = source_map.get("seed_estimate")
    count = 0
    processed = 0

    with open(csv_path, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            zone_id = str(row.get("zone_id", "")).strip()
            province = str(row.get("province", "")).strip() or SLUG_TO_NAME.get(slug, slug)
            name = str(row.get("name", "")).strip()
            center_lat = _float_or_none(row.get("center_lat"))
            center_lon = _float_or_none(row.get("center_lon"))
            radius_km = _float_or_none(row.get("radius_km"))
            if not zone_id or not name or center_lat is None or center_lon is None or radius_km is None:
                continue
            processed += 1
            source_id = _resolve_source_id(
                source_map,
                source_text=str(row.get("source", "")).strip(),
                source_type=str(row.get("source_type", "")).strip(),
                source_url=str(row.get("source_url", "")).strip(),
            ) or fallback_source
            payload = {
                "name": name,
                "center_lat": center_lat,
                "center_lon": center_lon,
                "radius_km": radius_km,
                "heat_rank": _int_or_none(row.get("heat_rank")),
                "demand_pool_conservative": _float_or_none(row.get("demand_pool_conservative")),
                "demand_pool_base": _float_or_none(row.get("demand_pool_base")),
                "demand_pool_upside": _float_or_none(row.get("demand_pool_upside")),
                "competition_pressure": str(row.get("competition_pressure", "")).strip() or None,
                "source_id": source_id,
                "source_url": str(row.get("source_url", "")).strip() or None,
                "verification_note": (
                    str(row.get("verification_note", "")).strip()
                    or str(row.get("capture_notes", "")).strip()
                    or None
                ),
                "confidence": str(row.get("confidence", "medium")).strip(),
                "capture_notes": str(row.get("capture_notes", "")).strip() or None,
                "last_verified_date": str(row.get("last_verified_date", "")).strip() or None,
                "updated_by": "ingest",
                "active": str(row.get("active", "true")).strip().lower() not in {"0", "false", "no"},
            }
            existing = session.query(HotZoneReference).filter_by(province=province, zone_id=zone_id).first()
            if existing:
                for key, value in payload.items():
                    setattr(existing, key, value)
            else:
                session.add(HotZoneReference(zone_id=zone_id, province=province, **payload))
                count += 1

    session.flush()
    total = session.query(HotZoneReference).filter_by(province=SLUG_TO_NAME.get(slug, slug)).count()
    print(f"  hot_zone_reference: {count} new, {total} total for {slug}")
    return {"new_rows": count, "processed_rows": processed, "file_found": 1}


def ingest_district_nodes(session, source_map: dict[str, int], slug: str) -> dict[str, int]:
    """Upsert district nodes from district_nodes_<slug>.csv."""
    csv_path = DATA_DIR / f"district_nodes_{slug}.csv"
    if not csv_path.exists():
        print(f"  SKIP district_node_reference - {csv_path.name} not found")
        return {"new_rows": 0, "processed_rows": 0, "file_found": 0}

    fallback_source = source_map.get("seed_estimate")
    count = 0
    processed = 0

    with open(csv_path, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            node_id = str(row.get("node_id", "")).strip()
            province = str(row.get("province", "")).strip() or SLUG_TO_NAME.get(slug, slug)
            district_name = str(row.get("district_name", "")).strip()
            name = str(row.get("name", "")).strip()
            lat = _float_or_none(row.get("lat"))
            lon = _float_or_none(row.get("lon"))
            if not node_id or not district_name or not name or lat is None or lon is None:
                continue
            processed += 1
            source_id = _resolve_source_id(
                source_map,
                source_text=str(row.get("source", "")).strip(),
                source_type=str(row.get("source_type", "")).strip(),
                source_url=str(row.get("source_url", "")).strip(),
            ) or fallback_source
            payload = {
                "district_name": district_name,
                "name": name,
                "node_type": str(row.get("node_type", "coverage_anchor")).strip() or "coverage_anchor",
                "lat": lat,
                "lon": lon,
                "radius_km": _float_or_none(row.get("radius_km")),
                "confidence_multiplier": _float_or_none(row.get("confidence_multiplier")),
                "source_id": source_id,
                "source_url": str(row.get("source_url", "")).strip() or None,
                "verification_note": (
                    str(row.get("verification_note", "")).strip()
                    or str(row.get("notes", "")).strip()
                    or None
                ),
                "confidence": str(row.get("confidence", "medium")).strip(),
                "notes": str(row.get("notes", "")).strip() or None,
                "updated_by": "ingest",
                "active": str(row.get("active", "true")).strip().lower() not in {"0", "false", "no"},
            }
            existing = session.query(DistrictNodeReference).filter_by(province=province, node_id=node_id).first()
            if existing:
                for key, value in payload.items():
                    setattr(existing, key, value)
            else:
                session.add(DistrictNodeReference(node_id=node_id, province=province, **payload))
                count += 1

    session.flush()
    total = session.query(DistrictNodeReference).filter_by(province=SLUG_TO_NAME.get(slug, slug)).count()
    print(f"  district_node_reference: {count} new, {total} total for {slug}")
    return {"new_rows": count, "processed_rows": processed, "file_found": 1}


def record_ingestion_run(session, slug: str, status: str, notes: str = "") -> int:
    """Record a province ingestion run."""
    now = datetime.utcnow()
    run = ProvinceIngestionRun(
        province=SLUG_TO_NAME.get(slug, slug),
        province_slug=slug,
        agent_name="opencode",
        model_name="big-pickle",
        started_at=now,
        finished_at=now,
        status=status,
        notes=notes.strip(),
    )
    session.add(run)
    session.flush()
    return run.id


def ingest_province(session, source_map: dict[str, int], slug: str) -> None:
    """Run full ingestion for a single province."""
    province_name = SLUG_TO_NAME.get(slug, slug)
    print(f"\n=== {province_name} ({slug}) ===")
    aadt_stats = ingest_aadt_segments(session, source_map, slug)
    poi_stats = ingest_poi_reference(session, source_map, slug)
    comp_stats = ingest_competitors(session, source_map, slug)
    business_area_stats = ingest_business_areas(session, source_map, slug)
    exclusion_stats = ingest_heatmap_exclusions(session, source_map, slug)
    hot_zone_stats = ingest_hot_zones(session, source_map, slug)
    district_node_stats = ingest_district_nodes(session, source_map, slug)

    total_new = (
        aadt_stats["new_rows"]
        + poi_stats["new_rows"]
        + comp_stats["new_rows"]
        + business_area_stats["new_rows"]
        + exclusion_stats["new_rows"]
        + hot_zone_stats["new_rows"]
        + district_node_stats["new_rows"]
    )
    files_found = (
        aadt_stats["file_found"]
        + poi_stats["file_found"]
        + comp_stats["file_found"]
        + business_area_stats["file_found"]
        + exclusion_stats["file_found"]
        + hot_zone_stats["file_found"]
        + district_node_stats["file_found"]
    )
    status = "imported_db" if files_found > 0 else "skipped"
    if files_found > 0:
        notes = (
            f"files:{files_found} "
            f"AADT:new={aadt_stats['new_rows']}/processed={aadt_stats['processed_rows']}/crosscheck_failures={aadt_stats['crosscheck_failures']} "
            f"POI:new={poi_stats['new_rows']}/processed={poi_stats['processed_rows']} "
            f"Competitors:new={comp_stats['new_rows']}/processed={comp_stats['processed_rows']} "
            f"BusinessAreas:new={business_area_stats['new_rows']}/processed={business_area_stats['processed_rows']} "
            f"Exclusions:new={exclusion_stats['new_rows']}/processed={exclusion_stats['processed_rows']} "
            f"HotZones:new={hot_zone_stats['new_rows']}/processed={hot_zone_stats['processed_rows']} "
            f"DistrictNodes:new={district_node_stats['new_rows']}/processed={district_node_stats['processed_rows']}"
        )
    else:
        notes = "No seed files found"
    record_ingestion_run(session, slug, status, notes)
    print(f"  Done - {total_new} new rows ingested")


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest reference CSV data into DB.")
    parser.add_argument("--province", "-p", type=str, default=None, help="Province slug (e.g. khon_kaen). Ingest all if omitted.")
    parser.add_argument(
        "--sync-reference",
        action="store_true",
        help="Verify Heat Map reference layers against CSV and create a DB dataset release.",
    )
    parser.add_argument(
        "--publish",
        action="store_true",
        help="Publish a verified reference release so the app may use DB-first data.",
    )
    parser.add_argument("--actor", default="reference_sync", help="Audit name recorded when publishing a reference release.")
    parser.add_argument("--sync-dlt", action="store_true", help="Upsert the latest normalized DLT provincial fleet snapshot into the database.")
    args = parser.parse_args()

    if args.publish and not args.sync_reference:
        parser.error("--publish requires --sync-reference")

    factory = get_session_factory()
    with factory() as session:
        slugs_to_run = [args.province] if args.province else PROVINCE_SLUGS
        if args.sync_dlt:
            source_map = seed_reference_sources(session)
            stats = ingest_dlt_province_fleet(session, source_map)
            session.commit()
            print(
                f"DLT fleet snapshot {stats['source_month']}: "
                f"{stats['new_rows']} new, {stats['processed_rows']} processed rows."
            )
            return
        if args.sync_reference:
            from .reference_sync import sync_province_reference

            for slug in slugs_to_run:
                result = sync_province_reference(session, slug, publish=args.publish, actor=args.actor)
                parity = result["parity"]
                print(
                    f"{slug}: {result['status']} release={result['dataset_version']} "
                    f"parity={'passed' if parity['passed'] else 'failed'}"
                )
            session.commit()
            print("\nReference sync complete.")
            return

        print("Seeding reference sources...")
        source_map = seed_reference_sources(session)

        print("\nIngesting district population from tha_pop_adm2_2023.csv...")
        ingest_district_population(session, source_map)

        for slug in slugs_to_run:
            ingest_province(session, source_map, slug)

        session.commit()
        print("\nIngestion complete.")


if __name__ == "__main__":
    main()
