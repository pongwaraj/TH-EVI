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
