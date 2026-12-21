"""Lamphun evidence gates: source fidelity, not a station-forecast accuracy test."""
import csv
import hashlib
import os
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from th_evi import spatial
from th_evi import constants
from th_evi.adoption import EVAdoptionModel
from th_evi.data import load_district_population_for_province
from th_evi.adoption import estimate_fleet_ev_population, estimate_fleet_ev_share
from th_evi.api import app
from th_evi.competition import competitor_evidence
from th_evi.location import LocationDemandModel
from scripts.prepare_lamphun_reference import district_for

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
EVIDENCE = DATA / "reference_evidence/lamphun_20261111"
DISTRICTS = {"Mueang Lamphun", "Mae Tha", "Ban Hong", "Li", "Thung Hua Chang", "Pa Sang", "Ban Thi", "Wiang Nong Long"}
pytestmark = pytest.mark.usefixtures("offline_surface_lookup")


def rows(name):
    with (DATA / name).open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def evidence(name):
    return json.loads((EVIDENCE/name).read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def clear_reference_caches():
    loaders = (spatial.load_pois_for_province, spatial.load_competitors_for_province,
               spatial.load_district_nodes_for_province, spatial.load_enriched_district_nodes)
    for loader in loaders: loader.cache_clear()
    yield
    for loader in loaders: loader.cache_clear()


def test_aadt_every_counter_matches_official_source_with_control_and_chainage():
    source = rows("reference_evidence/lamphun_20261111/doh_lamphun_2568_source.csv")
    bundled = [r for r in rows("aadt_2568.csv") if r["จังหวัด"].strip() == "ลำพูน"]
    keys = lambda rs: {(r["ทางหลวงสาย"].strip(), r["ตอนควบคุม"].strip(), r["จุดสำรวจ"].strip(),
                       r["ชื่อสายทาง"].strip(), int(r["รวม"])) for r in rs}
    official = keys(source)
    assert official == keys(bundled)
    reviewed = rows("aadt_lamphun_seed.csv")
    assert len(reviewed) == len(official) == 25
    assert {(r["route"], r["control_section"], r["km"], r["name"], int(r["aadt"])) for r in reviewed} == official
    assert {r["year_be"] for r in reviewed} == {"2568"}
    assert all(not r["lat"] and not r["lon"] for r in reviewed)
    # Existing English descriptions had Route 114 as Mueang-Pa Sang; retain
    # the official Doi Ti-Lamphun name instead of propagating that mismatch.
    assert next(r for r in reviewed if r["route"] == "114")["name"] == "ดอยติ - ลำพูน"


@pytest.mark.parametrize("province", ["Lamphun", "ลำพูน"])
def test_dlt_observed_passenger_anchor_replaces_generic_fleet(province):
    passenger = next(r for r in evidence("dlt_verification.json")["verified_segment_rows"]
                     if r["vehicle_segment"] == "ror1_passenger_car")
    assert passenger["source_month"] == "2569-10"
    assert estimate_fleet_ev_population(2026, province) == int(passenger["bev"]) == 380
    assert estimate_fleet_ev_share(2026, province) == pytest.approx(380/42138)
    assert int(passenger["bev"]) != 501  # All vehicle classes must not replace Ror.1.


@pytest.mark.parametrize("source", evidence("dlt_new_car_flow_verification.json")["sources"],
                         ids=lambda source: source["file"])
def test_dlt_original_workbook_checksum(source):
    # The source workbooks are external and excluded by the repository's *.xlsx rule.
    path = EVIDENCE / source["file"]
    if not path.exists() and os.environ.get("TH_EVI_REQUIRE_DLT_ORIGINALS") != "1":
        pytest.skip(f"Original workbook absent: {path.name}. Set TH_EVI_REQUIRE_DLT_ORIGINALS=1 for audit.")
    assert hashlib.sha256(path.read_bytes()).hexdigest() == source["sha256"]


@pytest.mark.parametrize("province", ["Lamphun", "ลำพูน"])
def test_dlt_new_car_flow_uses_lamphun_observations(province):
    flow = evidence("dlt_new_car_flow_verification.json")
    previous, current = flow["sources"]
    for source in (previous, current):
        assert sum(source["months"].values()) == source["total"]
        assert source["vehicle_class"] == "รย.1" and source["province"] == "ลำพูน"
    trailing = previous["months"]["Nov"] + previous["months"]["Dec"] + current["total"]
    assert previous["total"] == 478 and current["total"] == 565
    assert trailing == flow["trailing_12_months"]["sum"] == constants.PROVINCE_NEW_CAR_RATE["ลำพูน"] == 626
    model = EVAdoptionModel(province="ลำพูน", use_fleet_model=False)
    assert estimate_fleet_ev_population(2027, province) == 380 + int(trailing * model.get_ev_share(2027))


def test_drr_rural_traffic_inventory_is_attributable_and_totals_reconcile():
    meta = evidence("drr_aadt_2568_verification.json")
    path = EVIDENCE / meta["extract"]
    # The reference digest was made with CRLF. Git may check out LF.
    raw = path.read_bytes()
    canonical = raw.replace(b"\n", b"\r\n") if b"\r" not in raw else raw
    assert hashlib.sha256(canonical).hexdigest() == meta["extract_sha256"]
    with path.open(encoding="utf-8-sig", newline="") as handle:
        data = list(csv.DictReader(handle))
    assert len(data) == meta["row_count"] == 64
    assert len({row["road_code"] for row in data}) == len(data)
    categories = ("MC", "SV", "SVT", "TB2", "TB3", "T4", "ART3", "ART4", "ART5", "ART6", "BD", "DRT")
    assert all(row["budget_year"] == "2568" and row["road_code"].startswith("ลพ.")
               and sum(int(row[c]) for c in categories) == int(row["sum_AADT"]) for row in data)


@pytest.mark.parametrize("province", ["Lamphun", "ลำพูน"])
def test_traffic_api_exposes_full_province_source_without_fabricated_geolocation(province):
    response = TestClient(app).get("/api/highways", params={"province":province,"year_be":2568})
    assert response.status_code == 200
    result = response.json()
    assert len(result["segments"]) == 25
    assert result["source"]["year_be"] == 2568
    assert result["site_traffic_assignment_available"] is False
    assert all(r["lat"] is None and r["lon"] is None for r in result["segments"])
    route11 = [r for r in result["segments"] if r["route"] == 11]
    assert {(r["km"], r["aadt"]) for r in route11} == {("526+949",27487),("532+949",30463)}
    assert LocationDemandModel._find_nearest_highway(18.5911,99.0409,province) is None


def test_default_traffic_api_preserves_chiang_mai_and_rejects_unknown_year():
    client = TestClient(app)
    result = client.get("/api/highways").json()
    assert result["province"] == "เชียงใหม่" and result["segments"] and result["routes"]
    assert client.get("/api/highways?province=Lamphun&year_be=2567").status_code == 422


def test_poi_rows_cover_all_eight_districts_with_attributable_coordinates():
    pois=rows("poi_lamphun_seed.csv")
    boundaries=evidence("district_boundaries.json")["districts"]
    assert {r["district"] for r in pois} == DISTRICTS
    assert len({r["poi_id"] for r in pois}) == len(pois)
    for row in pois:
        assert row["source_url"].startswith("https://") and row["demand_role"]
        assert row["confidence"] in {"high","medium_high","medium","low","unknown"}
        assert district_for(float(row["lat"]),float(row["lon"]),boundaries) == row["district"]
    by_id={r["poi_id"]:r for r in pois}
    assert float(by_id["big_c_lamphun"]["lat"]) == pytest.approx(18.5911002)
    assert float(by_id["lamphun_hospital"]["lat"]) == pytest.approx(18.5823145)
    assert float(by_id["ban_thi_hospital"]["lat"]) > 18.65
    assert by_id["lamphun_industrial_estate"]["category"] == "office"
    assert by_id["lamphun_chatuchak_market"]["category"] == "local_market"
    assert "lotus_lamphun" not in by_id  # Unsupported generic superstore pin.


def test_retired_seed_rows_do_not_reappear_from_old_database(monkeypatch):
    retired=json.loads((DATA/"reference_retirements_lamphun.json").read_text(encoding="utf-8"))
    stale=[{"poi_id":key,"name":"old seed","lat":18.5,"lon":99} for key in retired["poi_id"]]
    stale.append({"poi_id":"manual_reviewed_addition","name":"manual","lat":18.6,"lon":99.03})
    monkeypatch.setattr(spatial,"_load_db_pois_for_province",lambda p:stale)
    monkeypatch.setattr(spatial,"_load_db_competitors_for_province",lambda p:[{"station_id":s} for s in retired["station_id"]])
    assert not set(retired["poi_id"]) & {r["poi_id"] for r in spatial.load_pois_for_province("Lamphun")}
    assert "manual_reviewed_addition" in {r["poi_id"] for r in spatial.load_pois_for_province("Lamphun")}
    assert not set(retired["station_id"]) & {r["station_id"] for r in spatial.load_competitors_for_province("Lamphun")}


def test_legacy_spatial_penalty_marks_missing_mg_power_as_assumed():
    mapped = spatial.load_competitors_for_province("Lamphun", include_nationwide_kml=False)
    mg = next(row for row in mapped if row["station_id"] == "lamphun_kml_35116180e441")
    _, contributions, _ = spatial.competitor_penalty_field(float(mg["lat"]), float(mg["lon"]), [mg])
    assert len(contributions) == 1
    assert contributions[0]["max_kw"] == 120
    assert contributions[0]["power_is_assumed"] is True


def test_competitor_coordinates_are_deduplicated_and_power_is_not_invented():
    mapped=spatial.load_competitors_for_province("Lamphun",include_nationwide_kml=False)
    displayed=spatial.load_competitors_for_province("ลำพูน",include_nationwide_kml=True)
    assert len(mapped) == 11 and len(displayed) == 17
    assert {r["station_id"] for r in mapped} < {r["station_id"] for r in displayed}
    by_id={r["station_id"]:r for r in mapped}
    for station_id in ("lamphun_kml_9d52120080d9","lamphun_kml_48cdde696572"):
        item=competitor_evidence(by_id[station_id])
        assert item["max_kw"] == 26 and item["guns"] == 1
        assert by_id[station_id]["verification_status"] == "verified"
    assert competitor_evidence(by_id["lamphun_kml_6bd71d4f4a6d"])["guns"] == 2
    assert competitor_evidence(by_id["lamphun_kml_35116180e441"])["max_kw"] is None
    assert all(not r.get("total_site_kw") for r in mapped)
    assert not any("Tesla" in r["name"] for r in displayed)


def test_pending_ac_inventory_is_explicit_and_not_scored_as_dc():
    pending=rows("reference_evidence/lamphun_20261111/competitor_verification_queue.csv")
    assert len(pending) == 6
    runtime={r["station_id"] for r in spatial.load_competitors_for_province("Lamphun",include_nationwide_kml=False)}
    displayed={r["station_id"]:r for r in spatial.load_competitors_for_province("Lamphun")}
    for row in pending:
        assert row["candidate_id"] not in runtime
        assert row["lat"] and row["lon"] and row["max_kw"] and row["guns"]
        assert competitor_evidence(displayed[row["candidate_id"]])["charging_type"] == "ac"
        assert competitor_evidence(displayed[row["candidate_id"]])["direct_dc_eligible"] is False
    assert evidence("competitor_review.json")["complete_inventory_claimed"] is False


def test_public_inventory_is_reconciled_by_province_boundary_not_name_only():
    snapshot=evidence("public_inventory_snapshot.json")
    assert snapshot["listed_rows"] == 18
    assert len(snapshot["lamphun_rows"]) == 17
    assert len(snapshot["excluded_wrong_province"]) == 1
    assert snapshot["excluded_wrong_province"][0]["id"] == "TESLA-lampangsuperchargers"
    client=TestClient(app)
    response=client.get("/api/chargers?province=Lamphun")
    assert response.status_code == 200
    stations=response.json()["stations"]
    assert len(stations) == 17
    assert sum(r["charging_type"]=="ac" for r in stations) == 6


def test_reviewed_dopa_population_reconciles_and_includes_all_wiang_nong_long_registrars():
    populations = load_district_population_for_province("Lamphun").set_index("district")["population"].to_dict()
    assert set(populations) == DISTRICTS
    assert sum(populations.values()) == 394944
    # DLA places Nong Luang, Nong Yuang and Wang Phang in Wiang Nong Long.
    assert populations["Wiang Nong Long"] == 5288 + 3470 + 7245


def test_service_nodes_cover_real_eight_districts_and_match_population_without_crash():
    nodes=spatial.load_enriched_district_nodes("Lamphun")
    assert {r["district_name"] for r in nodes} == DISTRICTS
    assert all(r.get("population") and .75 <= float(r["population_weight"]) <= 1.35 for r in nodes)
    mae_tha=next(r for r in nodes if r["district_name"]=="Mae Tha")
    assert float(mae_tha["lon"]) > 99.12  # Old seed was in the wrong corridor.


@pytest.mark.parametrize("mode", ["urban","community","district"])
def test_lamphun_heatmap_and_known_retail_click_load_after_reference_refresh(mode):
    from th_evi.heatmap import generate_province_heatmap
    result=generate_province_heatmap("Lamphun",year=2026,mode=mode,resolution_km=1)
    assert result["point_count"] > 0
    assert result["metadata"]["poi_count"] >= 44
    assert result["metadata"]["competitor_count"] == 11
    clicked=spatial.analyze_click_location(18.5911002,99.0408689,"Lamphun",year=2026,mode=mode)
    assert clicked["gross_area_demand_sessions"] > 0
    assert clicked["fleet_ev_share_pct"] == pytest.approx(.902,abs=.001)
