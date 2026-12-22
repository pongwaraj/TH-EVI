from th_evi import spatial
from th_evi.intercity import stop_traffic
from th_evi.heatmap import generate_province_heatmap

LAT, LON = 19.095801, 99.439748


def test_corridor_requires_reviewed_nearby_stop():
    row = {"poi_id": "phufahsai_cafe_mae_chedi_mai", "distance_km": 0}
    assert stop_traffic("เชียงราย", [row])["passenger_aadt"] == 11524
    assert not stop_traffic("Chiang Mai", [row])
    assert not stop_traffic("Chiang Rai", [dict(row, distance_km=1)])
    assert not stop_traffic("Chiang Rai", [dict(row, poi_id="other")])


def test_stop_click_matches_heatmap(monkeypatch):
    monkeypatch.setattr(spatial, "_post_json", lambda *args: {"elements": []})
    click = spatial.analyze_click_location(LAT, LON, "Chiang Rai", 2026, method="auto")
    heat = generate_province_heatmap("Chiang Rai", 2026, "base", 1, "urban", "auto")
    cell, = [p for p in heat["points"] if abs(p["lat"] - LAT) < heat["lat_step_deg"]/2
             and abs(p["lon"] - LON) < heat["lon_step_deg"]/2]
    assert cell["corridor"] == click["corridor"]
    assert cell["location_type"] == click["location_type"] == "highway"
    assert cell["aadt_used"] == click["aadt_used"] == 5762
    assert click["corridor"]["total_aadt"] == 27517
    assert click["gross_area_demand_sessions"] == click["base_sessions"]
    assert cell["intensity_layers"]["net"] > 0
    assert cell["aadt_source"] == click["aadt_source"]
    assert any(p["location_type"] != "highway" and "corridor" not in p for p in heat["points"])

def test_mitre_diesel_counter_and_rivals():
    row = {"poi_id": "shell_mitre_chomphu", "distance_km": 0.1}
    ref = stop_traffic("Lampang", [row])
    assert (ref["section"], ref["km"], ref["total_aadt"], ref["passenger_aadt"]) == (1104, "697+942", 59929, 39590)
    assert not stop_traffic("Chiang Rai", [row])
    assert not stop_traffic("Lampang", [dict(row, distance_km=1)])
    for include in (True, False):
        rivals = spatial.load_competitors_for_province("Lampang", include_nationwide_kml=include)
        ids = [r["station_id"] for r in rivals]
        assert "lampang_kml_9092320a6fe0" not in ids
        for sid in ("lampang_kml_208fd05ad325", "ptt_thavornchai_lampang_kmz", "lampang_kml_b258b85d6bd0"):
            assert ids.count(sid) == 1
