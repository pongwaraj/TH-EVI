"""Produce a reproducible Lamphun source/data/release-readiness audit locally.

No production credentials are read. The optional ingestion/parity check writes
only to outputs/lamphun_reference_20261112/review.sqlite3.
"""
from __future__ import annotations

import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
OUT = ROOT/"outputs/lamphun_reference_20261112"
EVIDENCE = ROOT/"data/reference_evidence/lamphun_20261111"


def rows(name):
    with (ROOT/"data"/name).open(encoding="utf-8-sig",newline="") as handle:
        return list(csv.DictReader(handle))


def main():
    from th_evi.db import create_session_factory
    from th_evi.reference_sync import sync_province_reference
    from th_evi.adoption import estimate_fleet_ev_population, estimate_fleet_ev_share
    from th_evi.data import load_district_population_for_province

    OUT.mkdir(parents=True,exist_ok=True)
    factory=create_session_factory(f"sqlite:///{(OUT/'review.sqlite3').as_posix()}")
    with factory() as session:
        first=sync_province_reference(session,"lamphun",publish=False,actor="lamphun_local_review")
        session.commit()
        second=sync_province_reference(session,"lamphun",publish=False,actor="lamphun_local_review")
        session.commit()
    if not first["parity"]["passed"] or not second["parity"]["passed"]:
        raise ValueError("Local ingestion parity failed")
    if first["dataset_version"] != second["dataset_version"]:
        raise ValueError("Repeated ingestion changed dataset version")
    poi=rows("poi_lamphun_seed.csv")
    dc=rows("competitors_lamphun_seed.csv")
    ac=rows("competitors_lamphun_inventory.csv")
    aadt=rows("aadt_lamphun_seed.csv")
    population = load_district_population_for_province("Lamphun")
    district_population = {r["district"]: int(r["population"]) for r in population.to_dict("records")}
    if len(district_population) != 8 or sum(district_population.values()) != 394944:
        raise ValueError("Lamphun district population does not reconcile to DOPA 2568")
    from scripts.prepare_lamphun_reference import district_for
    boundaries=json.loads((EVIDENCE/"district_boundaries.json").read_text(encoding="utf-8"))["districts"]
    for layer in (poi,dc,ac):
        for r in layer:
            if not r["source_url"] or not r["confidence"]:
                raise ValueError("Missing provenance")
            if district_for(float(r["lat"]),float(r["lon"]),boundaries) != r["district"]:
                raise ValueError("Wrong district")
    checklist=[
        {"id":"aadt_location","priority":"required_before_automated_site_traffic",
         "remaining":"Obtain official counter latitude/longitude or reviewed road-chainage geometry; the 25 source rows have route/control/km only. Do not substitute route maximum or seed pin."},
        {"id":"mg_hardware","priority":"operator_confirmation",
         "remaining":"MG CNX Lamphun: official locator omits kW and has anomalous Saturday hours; directory says 120 kW. Preserve unknown operator-confirmed power."},
        {"id":"directory_stations","priority":"operator_confirmation",
         "remaining":"PTT x3, BYD/Rever, Pepsi/Evolt and six AC-only listings: confirm current operation, public access, hardware, hours and network identity. Existing source URLs and exact pins are recorded."},
        {"id":"site_traffic","priority":"required_before_investment_case",
         "remaining":"Measure site frontage/direction/entrance traffic and practical access. AADT is neither site arrivals nor charging customers."},
        {"id":"forecast_validation","priority":"required_before_multi_year_forecast",
         "remaining":"The model now uses the observed Lamphun Ror.1 trailing 12-month registration flow as a constant baseline; future registrations and charging demand remain unvalidated forecasts."},
    ]
    tests={}
    for name,log_path,command in [
        ("final_full_suite",ROOT/"tmp/lamphun_full_final_tests.log","python -m pytest tests -q --disable-warnings --tb=short"),
        ("integration",ROOT/"tmp/lamphun_integration_tests.log","python -m pytest tests/test_lamphun_reference_data.py tests/test_reference_sync.py tests/test_map_layers_api.py tests/test_chargers_api.py -q --disable-warnings --tb=short"),
        ("work_order",ROOT/"tmp/lamphun_required_tests.log","python -m pytest tests/test_heatmap.py tests/test_spatial_click_analysis.py tests/test_evhub_data.py tests/test_db_schema.py -q --disable-warnings --tb=short"),
    ]:
        if log_path.exists():
            lines=log_path.read_text(encoding="utf-8",errors="replace").splitlines()
            summary=next((line for line in reversed(lines) if re.search(r"\d+ passed",line)),None)
            tests[name]={"command":command,"observed_summary":summary,"log":str(log_path),
                "environment":"bundled Python; PYTHONPATH=tmp/readiness_python_deps; isolated SQLite under tmp"}
    result={"reviewed_on":"2026-11-12","scope":"Lamphun only; common evidence standard for Chiang Mai, Lamphun, Lampang, Chiang Rai and Phayao",
        "counts":{"aadt_counters":len(aadt),"aadt_routes":len({r['route'] for r in aadt}),"poi":len(poi),
                  "district_nodes":len(rows('district_nodes_lamphun.csv')),"dc_or_mixed_stations":len(dc),"ac_only_mapped_stations":len(ac)},
        "poi_by_district":dict(sorted(Counter(r["district"] for r in poi).items())),
        "dopa_population_2568_by_district":district_population,
        "competitors_by_evidence":dict(Counter(r["verification_status"] for r in dc+ac)),
        "dlt_runtime_2026":{"passenger_bev":estimate_fleet_ev_population(2026,"Lamphun"),"passenger_fleet":42138,
                            "bev_share":estimate_fleet_ev_share(2026,"Lamphun"),"as_of":"2026-10-31"},
        "dlt_new_car_flow":json.loads((EVIDENCE/'dlt_new_car_flow_verification.json').read_text(encoding='utf-8')),
        "gates":{"row_provenance_present":True,"poi_and_competitor_district_boundaries_checked":True,
                 "duplicate_kml_ids_prevented":True,"placeholder_retirement_recorded":True,"local_db_parity":True,
                 "idempotent_local_sync":True,"operator_hardware_access_review_complete":False,
                 "automatic_site_traffic_ready":False,"investment_forecast_validated":False,"advance_to_next_phase":False},
        "source_verification":{"aadt":json.loads((EVIDENCE/'aadt_verification.json').read_text(encoding='utf-8')),
                               "drr_aadt_inventory":json.loads((EVIDENCE/'drr_aadt_2568_verification.json').read_text(encoding='utf-8')),
                               "additional_source_checks":json.loads((EVIDENCE/'additional_source_checks_20261112.json').read_text(encoding='utf-8')),
                               "public_inventory":json.loads((EVIDENCE/'competitor_review.json').read_text(encoding='utf-8'))},
        "local_release":first,"deployment":{"production_changed":False,"production_db_written":False,"published":False},
        "remaining_checks":checklist,"test_results":tests}
    (OUT/"audit.json").write_text(json.dumps(result,ensure_ascii=False,indent=2,default=str)+"\n",encoding="utf-8")
    (OUT/"local_release.json").write_text(json.dumps(first,ensure_ascii=False,indent=2,default=str)+"\n",encoding="utf-8")
    print(json.dumps({"counts":result['counts'],"local_db_parity":True,"dataset_version":first['dataset_version'],
                      "advance_to_next_phase":False,"output":str(OUT/'audit.json')},ensure_ascii=True))


if __name__=="__main__":
    main()
