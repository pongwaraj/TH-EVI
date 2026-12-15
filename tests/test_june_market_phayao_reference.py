import pytest

from th_evi.spatial import km_between, load_pois_for_province


def test_june_market_and_corrected_city_anchors_have_evidence():
    pois = {p['poi_id']: p for p in load_pois_for_province('Phayao')}
    market = pois['june_market_phayao']
    assert market['category'] == 'market_tourism'
    assert float(market['lat']) == pytest.approx(19.178148)
    assert float(market['lon']) == pytest.approx(99.888549)
    assert 'phayaocoffeeroaster.com' in market['notes']
    for poi_id, expected_lat, expected_lon, source_id in (
        ('tops_plaza_phayao', 19.1865827, 99.8935929, '1030605852'),
        ('phayao_bus_terminal', 19.1727424, 99.8982347, '534387041'),
        ('phayao_hospital', 19.1906557, 99.8766073, '7770128'),
    ):
        poi = pois[poi_id]
        assert km_between(float(poi['lat']), float(poi['lon']), expected_lat, expected_lon) < .01
        assert source_id in poi['notes']

def test_phayao_district_and_station_coverage():
    from th_evi.spatial import load_district_nodes_for_province, load_competitors_for_province
    from th_evi.competition import competitor_evidence

    districts = load_district_nodes_for_province("Phayao")
    assert len({row["district_name"] for row in districts}) == 9
    stations = {r["station_id"]: competitor_evidence(r) for r in
                load_competitors_for_province("Phayao", include_nationwide_kml=False)}
    assert stations["pea_volta_phayao_2"]["compatible_guns"] == 2
    assert stations["pea_volta_phayao_2"]["guns"] == 4
    assert stations["pea_volta_chun"]["max_kw"] == 26
    assert stations["ptt_wansiri_service"]["max_kw"] == 120
    assert sum(bool(s["guns"] and s["max_kw"]) for s in stations.values()) >= 10

    for key in ("mg_lanna_phayao", "pea_volta_chiang_muan"):
        assert stations[key]["max_kw"] == 120
        assert stations[key]["guns"] == 2
    assert len(stations) == 15
    assert all(s["guns"] and s["max_kw"] for s in stations.values())


def test_phayao_road_linkage_and_overrides():
    import csv
    from pathlib import Path
    from th_evi.location import LocationDemandModel
    from th_evi.phayao_traffic import counters, match_counter

    path = Path(__file__).resolve().parents[1] / "data/aadt_phayao_seed.csv"
    with path.open(encoding="utf-8-sig") as stream:
        expected = {(r["route"], r["km"], int(r["aadt"])) for r in csv.DictReader(stream)}
    assert len(expected) == len(counters()) == 32
    assert {(r["route"], r["km"], r["aadt"]) for r in counters()} == expected
    model = LocationDemandModel(province="Phayao")
    for r in counters():
        assert r["lines"]
        lat, lon = r["lat"], r["lon"]
        if r["apply"]:
            assert match_counter(lat, lon) == r
            assert model.estimate(lat, lon, 2026)["aadt_used"] == r["aadt"]
        else:
            assert match_counter(lat, lon) is None
        assert model.estimate(lat, lon, 2026, aadt=123)["aadt_used"] == 123
    assert match_counter(19.0, 99.5) is None

@pytest.mark.parametrize("resolution", [1.0, 0.5, 0.25])
def test_phayao_relocated_pois_contribute_on_land(resolution):
    from th_evi.heatmap import generate_province_heatmap
    from th_evi.phayao_water import on_water

    pois = load_pois_for_province("Phayao")
    surface = generate_province_heatmap("Phayao", 2026, "base", resolution, "urban", "auto")
    for key, lat, lon in [
        ("lotus_phayao", 19.1831966, 99.8972135),
        ("pt_pump_phayao_seed", 19.1958398, 99.8757695),
    ]:
        poi, = [p for p in pois if p["poi_id"] == key]
        assert not on_water(poi)
        assert km_between(float(poi["lat"]), float(poi["lon"]), lat, lon) < .01
        nearest = min(surface["points"], key=lambda p: km_between(lat, lon, p["lat"], p["lon"]))
        assert km_between(lat, lon, nearest["lat"], nearest["lon"]) <= resolution * .72
        assert poi["name"] in nearest["pois"]
        assert nearest["poi_score"] > 0
        assert nearest["intensity_layers"]["demand"] >= .1
