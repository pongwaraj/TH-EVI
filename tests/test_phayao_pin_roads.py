import pytest
from test_competitor_sensitivity import split_request
from th_evi.phayao_traffic import counters, passenger_counts, road_context


def test_counter_join_and_exclusions():
    cars = passenger_counts()
    for row in counters():
        key = row["route"],row["km"],row["aadt"]
        assert 0 < cars[key] <= row["aadt"]
        ref = road_context(row["lat"],row["lon"])["counter"]
        assert ref["matched"] == row["apply"]
        if row["apply"]:
            assert ref["passenger_aadt"] == cars[key]


def test_same_grid_different_frontage(monkeypatch):
    from th_evi import heatmap
    cell = dict(lat=19.147961,lon=99.912179,aadt_used=30850,location_type="suburban",
                aadt_source="doh_2568_estimated_road:1:836+967")
    monkeypatch.setattr(heatmap, "generate_province_heatmap",lambda *args:
                        dict(points=[cell],lat_step_deg=.005,lon_step_deg=.005))
    def pin(lon):
        return split_request(lat=cell["lat"],lon=lon).json()["assumptions"]
    assert pin(cell["lon"])["flow"] == 15385
    off = pin(cell["lon"]+.0022)
    assert off["source"] == "location_type_default" and off["flow"] == 8000
    assert not off["phayao_road"]["counter"]["matched"]
    cell["aadt_source"] = "location_type_default"
    cell["aadt_used"] = 8000
    assert pin(cell["lon"])["flow"] == 15385


def test_window_matches_full_day_and_replaces_proxy():
    sample = split_request(pin_traffic=dict(total=1000,accessible=400,window_share=.1)).json()
    full = split_request(pin_traffic=dict(total=10000,accessible=4000,full_days=1)).json()
    assert sample["scenarios"] == full["scenarios"]
    assert sample["assumptions"]["original_traffic"]["flow"] == 15385
    assert sample["evidence"]["traffic_basis"] == "window_estimate"
    assert sample["evidence"]["direction_basis"] == "pin_input"


@pytest.mark.parametrize("change",[dict(window_share=0),dict(window_share=1.1),dict(full_days=1),
                                    dict(accessible=101),dict(total=1.1),dict(window_share=1e-15)])
def test_invalid_window(change):
    assert split_request(pin_traffic=dict({"total":100,"accessible":40,"window_share":.1},**change)).status_code == 422
