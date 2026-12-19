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
