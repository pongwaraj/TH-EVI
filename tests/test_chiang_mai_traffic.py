import csv
from pathlib import Path

from fastapi.testclient import TestClient

from scripts.build_chiang_mai_traffic import road_chains
from th_evi import traffic
from th_evi.api import app
from th_evi.location import LocationDemandModel


def test_inventory_preserves_official_counts_and_never_maps_drr_totals_as_counters():
    with (Path(__file__).parents[1]/"data/aadt_2568.csv").open(encoding="utf-8-sig") as stream:
        original = {(r[0], r[1], r[3], int(r[14])) for r in csv.reader(stream) if r[-1].strip() == "เชียงใหม่"}
    roads = traffic.inventory()["roads"]
    assert len(original) == 81
    assert {(r["route"], c["section"], c["km"], c["aadt"]) for r in roads for c in r["counters"]} == original
    rural = [r for r in roads if r["agency"] == "DRR"]
    assert len(rural) == 86
    assert all(not r["counters"] and r["excluding_mc"] == r["total"]-r["motorcycles"] for r in rural)
    counters = TestClient(app).get("/api/traffic/chiang-mai").json()["counters"]
    assert len(counters) == 17
    assert {("1001","30+300",8996), ("1260","2+500",10332)} <= {
        (c["route"], c["km"], c["aadt"]) for c in counters
    }
    for row in counters:
        assert row["status"] == "interpolated_not_survey_gps"
        a, b = row["bracket_km"]
        assert a <= row["chainage"] <= b and b-a <= 1.2
        assert (row["route"], row["section"], row["km"], row["aadt"]) in original


def test_chainage_breaks_never_bridged():
    points = [(k, 18+k/111, 99) for k in (1, 1.5, 2, 5, 5.5, 6)]
    tracks = list(road_chains(points + [(1.3, 18.7, 99.3)]))
    assert sorted((t[0][0], t[-1][0]) for t in tracks) == [(1, 2), (5, 6)]
    road = {"counters": [{"chainage": 2.1}]}
    assert traffic.counter_on_track(road, points[:3], 2) is None
    assert traffic.counter_on_track(road, points[3:], 5) is None


def test_exact_section_never_inherits_higher_counter_or_cross_province():
    model = LocationDemandModel("Chiang Mai")
    for km, count in [("0+500", 64350), ("20+200", 11392)]:
        c = next(c for c in traffic.counter_locations() if c["route"]=="118" and c["km"]==km)
        p = c["lat"], c["lon"]
        estimate = model.estimate(*p, 2026, location_type="highway")
        assert estimate["aadt_used"] == count and estimate["aadt_source"] == "doh_section"
        assert model.estimate(*p, 2026, location_type="destination")["aadt_used"] == 5000
        assert model.estimate(*p, 2026, location_type="highway", aadt=123)["aadt_used"] == 123
        assert model._find_nearest_highway(*p, "Lamphun") is None
    assert model._find_nearest_highway(18.800458, 98.969746) is None


def test_context_and_missing_data_are_distinct_from_site_traffic():
    c = TestClient(app)
    for lat, lon, expected in [(18.800458,98.969746,"no_local_counter"), (18.810778,98.963339,"no_alignment"),
                               (18.8222883,99.0424964,"section_match"), (18.803613,99.030278,"road_total_only")]:
        response = c.post("/api/traffic/chiang-mai/context", json=dict(lat=lat,lon=lon)).json()
        assert response["traffic"]["status"] == expected
        if expected != "section_match":
            assert response["traffic"]["weight"] == 0
            assert "counter" not in response["traffic"]
    assert response["traffic"]["excluding_mc"] == 14273


def test_intersection_and_no_poi_do_not_invent_demand(monkeypatch):
    track = [(1,18,99),(2,18.009,99)]
    segments = [(dict(route=str(i), name="road"), track, *track) for i in (11, 118)]
    monkeypatch.setattr(traffic, "_index", lambda: {(1800,9900):segments})
    assert traffic.road_context(18.004,99)["status"] == "ambiguous"
    assert traffic.highway_aadt(18.004,99) is None
    monkeypatch.setattr(traffic, "road_context", lambda *a: dict(status="section_match",weight=.8,
                                                                counter={"aadt":60000}))
    rows = [dict(lat=18,lon=99,poi_score=n,model_sessions=5) for n in (0, 5)]
    assert traffic.screen_support(rows, 2026, "base")["blended_cells"] == 1
    assert rows[0]["traffic_prior"] == 0
    assert 2.5 < rows[1]["traffic_prior"] < 5


def test_access_report_requires_local_gate_and_consistent_turn():
    url = "/api/traffic/chiang-mai/access"
    c = TestClient(app)
    site = dict(lat=18.800458,lon=98.969746)
    turn = dict(lat=18.800458,lon=98.971)
    access = dict(gate=site, direction=2, forward=dict(kind="direct"), reverse=dict(kind="uturn",turn=turn))
    data = dict(site=site, access=access)
    result = c.post(url,json=data).json()
    assert "ทิศตะวันออก เข้าได้โดยตรง" in result["note"]
    assert "ทิศตะวันตก ต้องกลับรถ" in result["note"] and "แนวตรง" in result["note"]
    access["reverse"]["kind"] = "direct"
    assert c.post(url,json=data).status_code == 422
    access["reverse"] = {}
    access["gate"] = dict(lat=19,lon=99)
    assert c.post(url,json=data).status_code == 422


def test_passenger_proxy_only_for_local_unambiguous_counter(monkeypatch):
    from th_evi.demand_calibration import VENUES
    for key, (_, _, lat, lon) in VENUES.items():
        road = traffic.passenger_section("Chiang Mai", lat, lon)
        if key == "tce_ev_meta_mall":
            assert road["route"] == "118"
            assert road["counter"]["passenger_aadt"] == 44268
            assert traffic.passenger_section("Phayao", lat, lon) is None
        else:
            assert road is None
    for context in (dict(status="ambiguous"), dict(status="no_local_counter"),
                    dict(status="section_match", road_distance_m=76),
                    dict(status="section_match", road_distance_m=10, counter={"aadt":10})):
        monkeypatch.setattr(traffic, "road_context", lambda *_: context)
        assert traffic.passenger_section("Chiang Mai", 18.8, 99) is None
