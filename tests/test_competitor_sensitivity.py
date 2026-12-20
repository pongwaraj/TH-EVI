import pytest
from fastapi.testclient import TestClient
from th_evi.api import app

client = TestClient(app)
endpoint = "/api/charging-demand/site-preview"
payload = dict(province="พะเยา", lat=19.166897, lon=99.910588, year=2026,
               station=dict(guns=2, total_site_kw=120, max_kw_per_gun=120, operating_hours=24,
                            availability=.97, mean_active_kw=60, plug_overhead_minutes=5,
                            demand_in_open_hours_share=1),
               kernel_radius_km=3, outside_option_weight=1, average_session_kwh=30,
               scenarios=[dict(name="base", relative_access_attractiveness=1, market_multiplier=1)],
               public_access_assumed=True, allow_traffic_scenario=True,
               tourism=dict(model_return=True, month_weights=[1]*11+[2]))
ids = ["byd_hornbill_motor_phayao", "mg_lanna_phayao"]


def test_compare_and_reset():
    def result(**extra):
        response = client.post(endpoint, json={**payload, **extra})
        assert response.status_code == 200
        return response.json()

    base = result()
    a = base["assumptions"]
    removed = sum(c["pressure"] for c in a["competitors"] if c["station_id"] in ids)
    assert removed > 0
    previous = 0
    for w in [1, .5, 0]:
        r = result(competitor_weights=dict.fromkeys(ids, w))
        row = r["scenarios"][0]
        expected = a["competition"] - removed * (1-w)
        assert r["assumptions"]["competition"] == pytest.approx(expected)
        assert r["assumptions"]["pool"] == a["pool"]
        assert row["choice_share"] == pytest.approx(1/(2+expected))
        assert row["estimated_charging_visits_per_day"] > previous
        previous = row["estimated_charging_visits_per_day"]
        assert row["site_served_connector_kwh_per_day"] == pytest.approx(previous*30)
    assert result()["scenarios"] == base["scenarios"]


@pytest.mark.parametrize("weights", [{"unknown-station":0}, {ids[0]:-1}, {ids[1]:1.1}])
def test_reject_foreign_or_invalid_weights(weights):
    assert client.post(endpoint, json=dict(payload, competitor_weights=weights)).status_code == 422


def test_directional_pressure_and_manual_weights():
    def simulate(mode, weights=None):
        response = client.post(endpoint, json=dict(payload, rival_distance=mode, competitor_weights=weights or {}))
        assert response.status_code == 200
        return response.json()["assumptions"]
    base, out, back, both = [simulate(m) for m in ("straight", "outbound", "inbound", "balanced")]
    assert both["rival_routes"]["matched"] >= 9
    assert both["competition"] == pytest.approx((out["competition"] + back["competition"]) / 2)
    assert both["competition"] < base["competition"]
    assert both["pool"] == base["pool"]
    mg = next(c for c in both["competitors"] if c["station_id"] == ids[1])
    assert (mg["drive"]["out_m"], mg["drive"]["back_m"]) == (1711.8, 4425.5)
    assert simulate("balanced", {ids[1]: 0})["competition"] == pytest.approx(
        both["competition"] - mg["scenario_pressure"])


def test_road_scope_and_relocated_station():
    from th_evi.rival_routes import route_pressure
    row = dict(station_id=ids[1], lat=19.18, lon=99.9)
    candidate = dict(station_id=ids[1], pressure=.5, distance_km=1.)
    assert route_pressure("Phayao", 19.17, 99.9, [row], [candidate], 3, "straight") is None
    assert candidate["scenario_pressure"] == .5
    with pytest.raises(ValueError):
        route_pressure("Phayao", 19.17, 99.9, [row], [candidate], 3, "balanced")
    with pytest.raises(ValueError):
        route_pressure("Phayao", 19.18, 99.9, [row], [candidate], 3, "balanced")
