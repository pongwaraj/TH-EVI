import pytest
from th_evi.api import SiteDemandPreviewRequest, charging_site_preview
from th_evi.market import grid, calibration, capture, field, META, META_ID, utility


def estimate(**options):
    request = SiteDemandPreviewRequest(
        province="Phayao", lat=19.166897, lon=99.910588, year=2026, allow_traffic_scenario=True,
        station=dict(guns=4, total_site_kw=240, max_kw_per_gun=120, operating_hours=24,
                     availability=.97, mean_active_kw=60, plug_overhead_minutes=5, demand_in_open_hours_share=1),
        average_session_kwh=30, kernel_radius_km=3, outside_option_weight=1,
        scenarios=[dict(name="base", relative_access_attractiveness=1, market_multiplier=1)],
        public_access_assumed=True, market=options)
    return charging_site_preview(request)["scenarios"][0]["market"]


def test_reconcile_reference():
    ref = calibration()
    assert ref["orders"] == 1924
    assert ref["holdout_actual"] == 51
    assert ref["holdout_prediction"] == pytest.approx(1210/21)
    target = capture(field(*META,exclude=META_ID),utility(120,6)*ref["multiplier"])[1]
    assert target["effective_bev"]*1.75 / ref["observed_kwh_per_order"] == pytest.approx(1924/35)
    assert len(grid()[-1]) == 78


def test_nested_rings_and_traffic():
    m = estimate()
    small, big = m["rings"]
    assert small["population"] < big["population"]
    assert small["rivals"] == 7 and big["rivals"] == 10
    assert small["resident_visits"] < big["resident_visits"]
    for ring in m["rings"]:
        assert ring["market_visits"] == pytest.approx(ring["resident_visits"]+m["through_visits"]+m["visitor_visits"])
        assert 0 <= ring["station_visits"] <= ring["market_visits"]
    assert m["station_visits"] == pytest.approx(big["station_visits"])
    assert m["energy"] == pytest.approx(m["station_visits"]*30)
    assert m["station_visits"] == pytest.approx(sum(v["days"]*v["visits"] for v in m["day_types"].values())/365)
    assert estimate(through_share=0)["station_visits"] == pytest.approx(m["zero_through"])
    assert estimate(transfer=0)["station_visits"] == pytest.approx(m["no_transfer"])
    assert estimate(public_dc_share=0)["station_visits"] == pytest.approx(m["road_captured"])


def test_market_comparison_preserves_pin_evidence_and_direct_segments():
    from test_competitor_sensitivity import split_request
    inputs = dict(pin_traffic=dict(full_days=2, total=20000, accessible=8000),
                  direct_visits=dict(attempts_per_day=4, already_in_road_or_tourism=1))
    original = split_request(**inputs).json()
    response = split_request(**inputs, market={})
    assert response.status_code == 200
    result = response.json()
    assert result["market_basis"]["includes_traffic"]
    assert result["assumptions"]["source"] == "user_pin_counts"
    assert result["evidence"] == original["evidence"]
    row = result["scenarios"][0]
    market = row.pop("market")
    assert row == original["scenarios"][0]
    assert row["served_segments"]["direct"]["sessions"] > 0
    assert [r["radius"] for r in market["rings"]] == [5, 10]
    assert market == split_request(pin_traffic=inputs["pin_traffic"], market={}).json()["scenarios"][0]["market"]
