"""Repair only the legacy imported competitor records around Meta Mall.

Run as python -m scripts.reconcile_meta_mall --target local|cloud [--apply].
The default is a transactional rehearsal. No database schema changes.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import create_engine, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from scripts.publish_chiang_mai_pilot import load_database_url
from th_evi import db, market, spatial
from th_evi.competition import competitor_evidence, distance_km

ROOT = Path(__file__).resolve().parents[1]
PROVINCE = "Chiang Mai"
REPAIR = "meta_mall_dc_evidence_v1"
IDS = {
    "altervim_lotus_khamtieng", "elex_max_chiangmai_ram", "ev_egat_one_nimman",
    "fair_super_charge_greenbus", "onion_maya", "pea_volta_bangchak_superhighway",
    "pea_volta_hub_chiangmai_gmaps", "ptt_ev_station_don_jan", "ptt_ev_station_mahidon",
    "ptt_ev_station_nong_hoi", "ptt_ev_station_payap", "ptt_ev_station_ruamchock",
    "shell_recharge_mahidol", "super_ev_hub_cultural_center",
}


def sources():
    # Read reviewed branch data without supplementing it from either target DB.
    with patch.object(spatial, "_load_db_competitors_for_province", return_value=[]), \
         patch.object(spatial, "_has_published_database_release", return_value=False):
        rows = spatial.load_competitors_for_province.__wrapped__(PROVINCE)
    return {row["station_id"]: row for row in rows if row["station_id"] in IDS}


def desired(row):
    evidence = competitor_evidence(row)
    if not evidence["direct_dc_eligible"] or not evidence["source_url"] or not evidence["guns"]:
        raise ValueError(row["station_id"])
    connector = row["connector_summary"]
    if row.get("ccs2"):
        connector = f'{int(row["ccs2"])} CCS2, {int(evidence["guns"])} DC heads total'
    return dict(lat=float(row["lat"]), lon=float(row["lon"]), gun_count=int(evidence["guns"]), dc_fast=True, max_kw=evidence["max_kw"],
                total_site_kw=evidence["total_site_kw"], connector_summary=connector,
                power_summary=row.get("power_summary") or f'{evidence["max_kw"]:g} kW DC maximum',
                source_url=evidence["source_url"], verification_status=row["verification_status"],
                network=row["network"])


def changes(record, source):
    # The old One Nimman pin was at the car park before the operator-feed review.
    old_pin = (record.station_id == "ev_egat_one_nimman"
               and (record.lat, record.lon) == (18.80034, 98.96915))
    distance = distance_km(record.lat, record.lon, float(source["lat"]), float(source["lon"]))
    if not record.active or record.status or distance > (.025 if old_pin else .01):
        raise ValueError(f"Check location/access for {record.station_id}")
    delta = {k: v for k, v in desired(source).items() if getattr(record, k) != v}
    if delta and (record.updated_by not in ("charging_pilot_evidence_backfill", "ingest")
                  or record.updated_at.date().isoformat() > "2026-10-17"):
        raise ValueError(f"Protect newer or manually edited record {record.station_id}")
    return delta


def snapshot():
    spatial.load_competitors_for_province.cache_clear()
    spatial._has_published_database_release.cache_clear()
    market.calibration.cache_clear()
    return market.calibration()


def reconcile(engine, target, apply=False):
    refs = sources()
    table = db.ChargerCompetitor
    with engine.connect() as conn, conn.begin() as tx, Session(bind=conn) as session, \
         patch.object(db, "SessionLocal", sessionmaker(bind=conn)):
        rows = session.scalars(select(table).where(
            table.province.in_(spatial._canonical_province_names(PROVINCE)),
            table.station_id.in_(IDS)).with_for_update()).all()
        if len(rows) != len(IDS) or {r.station_id for r in rows} != IDS:
            raise ValueError("Missing or duplicate target rows")
        before = snapshot()
        updates = [(row, changes(row, refs[row.station_id])) for row in rows]
        backup = [{c.name: getattr(r, c.name) for c in table.__table__.columns}
                  for r, delta in updates if delta]
        if apply and backup:
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
            path = ROOT / "tmp" / f"meta_dc_backup_{target}_{stamp}.json"
            path.parent.mkdir(exist_ok=True)
            path.write_text(json.dumps(backup, default=str, ensure_ascii=False), encoding="utf8")
            print("Backup", path.name)
        for record, delta in updates:
            if delta:
                for key, value in delta.items():
                    setattr(record, key, value)
                record.updated_by = REPAIR
        session.flush()
        after = snapshot()
        with patch.object(spatial, "_load_db_competitors_for_province", return_value=[]), \
             patch.object(spatial, "_has_published_database_release", return_value=False):
            spatial.load_competitors_for_province.cache_clear()
            market.calibration.cache_clear()
            expected = market.calibration()
        spatial.load_competitors_for_province.cache_clear()
        market.calibration.cache_clear()
        if after != expected or (after["rivals_5km"], after["rivals_10km"]) != (13, 39):
            raise ValueError(f"Calibration mismatch: {after} vs {expected}")
        print(target, "apply" if apply else "rehearsal", len(backup), before, after)
        if not apply:
            tx.rollback()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", choices=("local", "cloud"), required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    url = db.DEFAULT_DB_URL
    if args.target == "cloud":
        url = load_database_url(ROOT / ".env.vercel.production")
        if not (make_url(url).host or "").endswith(".neon.tech"):
            raise ValueError("Unexpected production host")
    reconcile(create_engine(url), args.target, args.apply)
