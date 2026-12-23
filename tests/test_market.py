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


def test_cooperative_choice_once(monkeypatch):
    import th_evi.market as market
    request = SiteDemandPreviewRequest(
        province="Phayao", lat=19.1669363, lon=99.9106083, year=2026, rival_distance="straight",
        allow_traffic_scenario=True, market={"origin_mix":False}, public_access_assumed=True,
        station=dict(guns=4, total_site_kw=240, max_kw_per_gun=120, operating_hours=24,
                     availability=.97, mean_active_kw=60, plug_overhead_minutes=5,
                     demand_in_open_hours_share=1),
        average_session_kwh=35, kernel_radius_km=3, outside_option_weight=1,
        scenarios=[dict(name="base", relative_access_attractiveness=1, market_multiplier=1)])
    ref = market.calibration()
    assert ref["observed_kwh_per_order"] == pytest.approx(30834.74/1210)
    assert ref["holdout_unknown_orders"] == 311
    row = charging_site_preview(request)["scenarios"][0]
    m = row["market"]
    ring = m["rings"][-1]
    assert ring["rivals"] == 10
    road = m["through_visits"] + m["visitor_visits"]
    chosen = ring["resident_visits"]*ring["share"] + road*row["choice_share"]
    assert m["accounting"]["gross"] == pytest.approx(ring["resident_visits"]+road)
    assert m["accounting"]["after_choice"] == pytest.approx(chosen)
    assert m["station_visits"] == pytest.approx(chosen*.97)
    assert m["station_visits"] == pytest.approx(3.15138231)
    monkeypatch.setattr(market, "calibration", lambda: dict(ref, multiplier=15.94509856))
    previous = charging_site_preview(request)["scenarios"][0]["market"]
    assert previous["station_visits"] == pytest.approx(3.27497616)
    assert previous["road_captured"] == pytest.approx(m["road_captured"])


def test_coop_diversion_balances_and_route_fallback():
    request = dict(
        province="Phayao", lat=19.1669363, lon=99.9106083, year=2026,
        allow_traffic_scenario=True, market={"origin_mix":False}, public_access_assumed=True,
        station=dict(guns=4, total_site_kw=240, max_kw_per_gun=120, operating_hours=24,
                     availability=.97, mean_active_kw=60, plug_overhead_minutes=5,
                     demand_in_open_hours_share=1),
        average_session_kwh=35, kernel_radius_km=3, outside_option_weight=1,
        scenarios=[dict(name="base", relative_access_attractiveness=1, market_multiplier=1)])

    def run(**updates):
        result = charging_site_preview(SiteDemandPreviewRequest(**{**request, **updates}))
        return result["scenarios"][0]["market"]

    m = run()
    d = m["diversion"]
    assert m["station_visits"] == pytest.approx(3.5733217)
    assert m["station_visits"] == pytest.approx(d["local"]+d["through"]+d["visitor"])
    assert m["station_visits"] == pytest.approx(
        sum(c["visits"] for c in d["stations"])+d["other_stations"]+d["outside"])
    assert len({c["station_id"] for c in d["stations"]}) == 10
    assert m["rings"][-1]["bev"] == pytest.approx(161.4159)
    straight = run(rival_distance="straight")
    assert straight["resident_captured"] == pytest.approx(d["local"])
    assert straight["station_visits"] == pytest.approx(3.15138231)
    removed = run(competitor_weights={"mg_lanna_phayao":0})
    assert removed["station_visits"] > m["station_visits"]
    assert next(c["visits"] for c in removed["diversion"]["stations"]
                if c["station_id"]=="mg_lanna_phayao") == 0
    capped = run(station={**request["station"], "operating_hours":1, "guns":1})
    dd = capped["diversion"]
    assert capped["station_visits"] < m["station_visits"]
    assert sum(c["visits"] for c in dd["stations"])+dd["outside"]+dd["other_stations"] == pytest.approx(capped["station_visits"])
    partial = run(kernel_radius_km=5)
    assert partial["station_visits"] == pytest.approx(run(kernel_radius_km=5, rival_distance="straight")["station_visits"])
    assert len(partial["diversion"]["stations"]) == 11


def test_origin_and_destination_accounting():
    current = estimate()
    old = estimate(origin_mix=False)
    assert current["origin_mix_used"]
    assert current["through_bev_share"] == pytest.approx(.03113529594)
    assert current["through_visits"] > old["through_visits"]
    assert current["resident_captured"] == old["resident_captured"]
    assert current["visitor_visits"] == old["visitor_visits"]
    assert estimate(local_bev=200)["rings"][-1]["bev"] == pytest.approx(200)
    assert estimate(local_bev=0)["resident_captured"] == 0
    inputs = dict(destination_cars=10, destination_rate=.2)
    assert estimate(**inputs)["station_visits"] == current["station_visits"]
    extra = estimate(**inputs, destination_overlap=.5)
    assert extra["destination_served"] == pytest.approx(.97)
    assert extra["station_visits"] == pytest.approx(current["station_visits"]+.97)
    d = extra["diversion"]
    assert d["local"]+d["visitor"]+d["through"]+extra["destination_served"] == pytest.approx(extra["station_visits"])
    capped = estimate(destination_cars=10000, destination_rate=1, destination_overlap=0)
    assert capped["destination_served"] < 10000


@pytest.mark.parametrize("hint,kind,regular", [
    ("สหกรณ์การเกษตร","cooperative",2.7), ("office","office",2.7),
    ("ตลาดสด","market",2.7), ("อพาร์ตเมนต์","residential",2.7),
    ("จุดพักรถ","road",1.8), ("ปั๊มน้ำมัน","fuel",1.8),
    ("cafe","cafe",1.8), ("Meta Mall","mall",10*706/1210)])
def test_session_profiles(hint,kind,regular):
    from th_evi.api import MarketOptions
    from th_evi.venue_sessions import session_mix
    result = session_mix(MarketOptions(venue_hint=hint).model_dump(),18,99,[4,3,1,2])
    assert result["venue"] == kind
    assert result["regular"] == pytest.approx(regular)
    assert result["regular"]+result["casual"] == pytest.approx(10)


def test_incremental_members():
    base = estimate()
    assert base["session_mix"]["venue"] == "cooperative"
    params = dict(members=20, monthly_visits=3)
    assert estimate(**params)["station_visits"] == base["station_visits"]
    result = estimate(**params,member_overlap=.5)
    mix = result["session_mix"]
    assert mix["member_served"] == pytest.approx(.97)
    assert mix["casual"] == pytest.approx(base["session_mix"]["casual"])
    assert result["station_visits"] == pytest.approx(base["station_visits"]+.97)
    assert estimate(regular_share=0)["session_mix"]["regular"] == 0
    assert estimate(regular_share=1)["session_mix"]["casual"] == 0
    assert estimate(venue="road")["station_visits"] == base["station_visits"]
    capped = estimate(members=10000, monthly_visits=10, member_overlap=0)
    assert capped["session_mix"]["total"] == pytest.approx(capped["station_visits"])
