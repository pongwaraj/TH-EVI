"""Reconcile the reviewed TH-EVI databases. Default is a rollback rehearsal."""
import argparse
import csv
import json
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from scripts.publish_chiang_mai_pilot import load_database_url
from th_evi import db, spatial

ROOT = Path(__file__).resolve().parents[1]
KEYS = {
    db.AADTSegment: "province route_number segment_name km_start year_be",
    db.DLTProvinceFleetSnapshot: "province source_month vehicle_segment",
    db.POIReference: "province poi_id",
    db.ChargerCompetitor: "province station_id",
    db.BusinessAreaReference: "province business_area_id",
    db.HeatmapExclusionReference: "province exclusion_id",
    db.HotZoneReference: "province zone_id",
    db.DistrictNodeReference: "province node_id",
    db.ReferenceDatasetRelease: "province_slug dataset_version",
}
LAYERS = list(KEYS)[:4]
LEGACY = {
    "nrm_mg_supercharge_korat_seed", "nrm_pea_volta_korat_city_seed",
    "nrm_ev_station_pluz_pakchong_seed", "nrm_ev_station_pluz_the_mall_seed",
    "ry_mg_supercharge_pluakdaeng_seed", "ry_ev_station_pluz_pluakdaeng_seed",
}


def index(model, rows):
    result = {}
    for row in rows:
        key = tuple(row[k] for k in KEYS[model].split())
        if key in result:
            raise ValueError(f"Duplicate {model.__name__} {key}")
        result[key] = row
    return result


def read(conn, model):
    return index(model, conn.execute(select(model.__table__)).mappings())


def payload(row):
    return {k: v for k, v in row.items() if k not in
            ("id", "created_at", "updated_at", "imported_at")}


def write(conn, model, old, desired):
    table = model.__table__
    inserts = []
    updates = 0
    for key, row in desired.items():
        if key not in old:
            inserts.append({k: v for k, v in row.items() if k != "id"})
        elif payload(old[key]) != payload(row):
            conn.execute(table.update().where(table.c.id == old[key]["id"]).values(
                **{k: v for k, v in row.items() if k not in ("id", "created_at")}))
            updates += 1
    if inserts:
        conn.execute(table.insert(), inserts)
    print(model.__name__, "insert", len(inserts), "update", updates, flush=True)


def restore_operator_evidence(row):
    """Replace only the old provisional Fang equipment, preserving access and location."""
    if (row.get("station_id") != "pea_volta_fang"
            or row.get("updated_by") != "charging_pilot_evidence_backfill"
            or row.get("power_summary") != "Interim modeling assumption: 1 DC gun at 50 kW pending in-app audit"
            or row.get("max_kw") != 50 or row.get("gun_count") != 1
            or not row.get("active") or row.get("verification_status") != "verified"):
        return row
    evidence = spatial._review_cm_inventory([dict(row)])[0]
    if evidence.get("source_grade") != "operator" or evidence.get("ccs2") != 1:
        raise ValueError("Missing PEA evidence")
    return dict(row, max_kw=evidence["max_kw"], gun_count=evidence["gun_count"],
                connector_summary="1 CCS2", power_summary="", source_url=evidence["source_url"],
                verification_note=evidence["review_note"], notes=evidence["review_note"],
                updated_by="operator_review_20261213")


def supplement(model, local, cloud):
    desired = dict(cloud)
    if model == db.ChargerCompetitor:
        desired = {k: restore_operator_evidence(v) for k, v in cloud.items()}
    for key in sorted(local.keys() - cloud.keys()):
        if model not in (db.POIReference, db.ChargerCompetitor):
            raise ValueError(f"Review local-only record {key}")
        province, code = key
        loader = (spatial.load_pois_for_province if model == db.POIReference
                  else spatial.load_competitors_for_province)
        row = dict(local[key])
        if row.get("updated_by") not in (None, "ingest"):
            raise ValueError(f"Review local edit {key}")
        if code in LEGACY and model == db.ChargerCompetitor:
            row["active"] = False
        elif code not in {r[KEYS[model].split()[1]] for r in loader(province)}:
            raise ValueError(f"No bundled evidence {key}")
        desired[key] = row
    return desired


def sync(local, cloud):
    sources = [dict(c.execute(select(db.ReferenceSource.id, db.ReferenceSource.source_name)).all())
               for c in (local, cloud)]
    if sources[0] != sources[1]:
        raise ValueError("Reference source IDs differ")
    releases = read(cloud, db.ReferenceDatasetRelease)
    published = {r["province"] for r in releases.values()
                 if r["status"] == "published" and r["parity_passed"]}
    for model in KEYS:
        a, b = read(local, model), read(cloud, model)
        if model in LAYERS:
            with patch.object(spatial, "_load_db_pois_for_province", return_value=[]), \
                 patch.object(spatial, "_load_db_competitors_for_province", return_value=[]), \
                 patch.object(spatial, "_has_published_database_release", return_value=False):
                desired = supplement(model, a, b)
            write(cloud, model, b, desired)
        else:
            # Published precedence also governs the four auxiliary Heat Map layers.
            desired = {k: r for k, r in b.items() if r["province"] in published}
            if any(a[k]["province"] in published for k in a.keys() - b.keys()):
                raise ValueError(f"Local-only published {model.__name__}")
        for key in a.keys() & desired.keys():
            if (a[key].get("updated_by") not in (None, "ingest", "charging_pilot_evidence_backfill")
                    and payload(a[key]) != payload(desired[key])):
                raise ValueError(f"Review local edits before replacing {key}")
        write(local, model, a, desired)


def effective(conn):
    results = {}
    loaders = (spatial.load_pois_for_province, spatial.load_competitors_for_province)
    with patch.object(db, "SessionLocal", sessionmaker(bind=conn)):
        for fn in (*loaders, spatial._has_published_database_release):
            fn.cache_clear()
        for th, province in spatial.THAILAND_PROVINCE_PAIRS:
            results[province] = [sorted(json.dumps({str(k): v for k, v in row.items()}, sort_keys=True, default=str)
                                        for row in fn(province)) for fn in loaders]
    return results


def validate_fleet(rows):
    files = [ROOT / f"data/evhub_dlt_fleet_2569_{m}.csv" for m in ("09", "10", "11")]
    expected = {}
    for path in files:
        with path.open(encoding="utf-8-sig") as f:
            expected.update(index(db.DLTProvinceFleetSnapshot, csv.DictReader(f)))
    for key, r in expected.items():
        for field in ("total_vehicles", "gasoline", "diesel", "bev", "hev_gasoline",
                      "hev_diesel", "phev_gasoline", "phev_diesel"):
            if key not in rows or rows[key][field] != int(r[field]):
                raise ValueError(f"DLT source mismatch {key} {field}")


def audit(local, cloud, report):
    counts = {}
    for model in LAYERS:
        a, b = [{k: payload(v) for k, v in read(c, model).items()} for c in (local, cloud)]
        if a != b:
            raise ValueError(f"Mismatch {model.__name__} {next(k for k in a.keys() | b.keys() if a.get(k)!=b.get(k))}")
        if model == db.DLTProvinceFleetSnapshot:
            validate_fleet(a)
        counts[model] = [r["province"] for r in a.values() if r.get("active", True)]
    # Use a local in-memory copy to exercise every loader without hundreds of WAN queries.
    with create_engine("sqlite://").begin() as mirror:
        db.Base.metadata.create_all(mirror)
        for model in (db.POIReference, db.ChargerCompetitor, db.ReferenceDatasetRelease):
            mirror.execute(model.__table__.insert(), [dict(r, updated_at=r.get('updated_at') or r['created_at']) if model in LAYERS else dict(r) for r in read(cloud, model).values()])
        left, right = effective(local), effective(mirror)
    import pandas as pd
    traffic = [pd.read_csv(ROOT / f"data/aadt_{year}.csv").iloc[:, -1].str.strip().value_counts()
               for year in (2566, 2568)]
    origins = set(pd.read_csv(ROOT / "data/visitor_origins_256910.csv").province)
    report.parent.mkdir(parents=True, exist_ok=True)
    with report.open("w", encoding="utf-8-sig", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(["province", "AADT_SQL", "DLT_SQL", "POI_SQL", "competitors_SQL",
                         "DOH_2566", "DOH_2568", "visitor_fleet", "POI_merged", "competitors_merged", "match"])
        for th, p in spatial.THAILAND_PROVINCE_PAIRS:
            dlt = "อยุธยา" if th == "พระนครศรีอยุธยา" else th
            writer.writerow([th, *[counts[m].count(dlt if m == db.DLTProvinceFleetSnapshot else p)
                                   for m in LAYERS], *[t.get(th, 0) for t in traffic],
                             th in origins, *map(len, left[p]), left[p] == right[p]])
    if len(left) != 77 or left != right:
        raise ValueError([p for p in left if left[p] != right[p]])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true")
    mode.add_argument("--audit-only", action="store_true", help="Check existing records without proposing writes")
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    if not db.DEFAULT_DB_URL.startswith("sqlite:"):
        raise ValueError("Local SQLite required")
    url = load_database_url(ROOT / ".env.vercel.production")
    if not url.startswith("postgresql"):
        raise ValueError("Cloud PostgreSQL required")
    with create_engine(db.DEFAULT_DB_URL).begin() as local, create_engine(url, isolation_level="REPEATABLE READ").begin() as cloud:
        if not args.audit_only:
            sync(local, cloud)
        audit(local, cloud, args.report)
        if not args.apply:
            cloud.rollback()
            local.rollback()
    print("verified" if args.audit_only else "applied" if args.apply else "rolled back")


if __name__ == "__main__":
    main()
