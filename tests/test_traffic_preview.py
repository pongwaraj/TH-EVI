from dataclasses import replace
import pytest

from th_evi.api import SiteDemandPreviewRequest, charging_site_preview
from th_evi.site_demand import ProposedStation
from th_evi.traffic_preview import queue, sizing

station = ProposedStation(4, 240, 120, 24, .97, 60, 5, 1)


def estimate(at=station, lat=19.166897, lon=99.910588, energy=None, **opts):
    return charging_site_preview(SiteDemandPreviewRequest(
        province="Phayao", tourism=opts, lat=lat, lon=lon, year=2026, station=vars(at),
        average_session_kwh=energy, kernel_radius_km=3, outside_option_weight=1,
        scenarios=[dict(name="base", relative_access_attractiveness=1, market_multiplier=1)],
        public_access_assumed=True, allow_traffic_scenario=True))


def test_road_flow_and_station_choice():
    result = estimate()
    assert result["assumptions"]["flow"] == 15385
    row = result["scenarios"][0]
    visits = row["estimated_charging_visits_per_day"]
    a = result["assumptions"]
    assert a["tourism"]["baseline_pool"] == pytest.approx(15385 * .5 * a["fleet_share"] * .08)
    assert visits == pytest.approx((a["tourism"]["baseline_pool"] + a["tourism"]["pool_delta"])
                                   * row["choice_share"] * .97)
    assert row["site_served_connector_kwh_per_day"] == pytest.approx(30 * visits)
    assert estimate(lat=19.1668, lon=99.9104)["assumptions"]["flow"] == 15385
    assert estimate(energy=25)["scenarios"][0]["site_served_connector_kwh_per_day"] == pytest.approx(25 * visits)
    smaller = replace(station, total_site_kw=120, guns=2)
    assert estimate(smaller)["scenarios"][0]["estimated_charging_visits_per_day"] < visits
    assert not result["forecast_available"]


def test_queue_and_minimum_size():
    assert queue(station, 30, 0) == 0
    assert queue(station, 30, 200) is None
    assert queue(station, 30, 20) < queue(replace(station, guns=2), 30, 20)
    assert sizing(station, 30, 20)["bays"] > 1
    assert sizing(station, 30, 1)["kw"] == 30


def test_tourism_residual_and_annual_totals():
    from th_evi.tourism import annual_counts
    assert len(annual_counts()) == 154
    assert sum(annual_counts().values()) == 2 * 357108948
    result = estimate()
    mix = result["assumptions"]["tourism"]
    assert mix["annual_visitors"] == 1143551
    assert mix["distance_km"] < mix["radius_km"]
    row = result["scenarios"][0]
    assert 0 < row["tourism_delta"] < row["tourist_visits"]
    baseline = result["assumptions"]["fleet_share"] * .08 * .5 * mix["overlap_cars"]
    assert row["tourism_delta"] == pytest.approx(row["tourist_visits"] - baseline * row["choice_share"] * .97)
    assert mix["allocated_share"] == .30
    assert mix["mapped_route"] and mix["entrance"] == "mapped_uturn"
    assert mix["traveller_bev_share"] > result["assumptions"]["fleet_share"]
    assert mix["charge_rate"] > .2


def test_only_attractions_and_no_stacking(monkeypatch):
    from th_evi.tourism import visitor_mix
    from th_evi.api import VisitorOptions
    from th_evi import spatial
    options = VisitorOptions().model_dump()
    sites = [dict(category=k, lat=19.17, lon=99.9) for k in ("hotel", "recreation", "school")]
    monkeypatch.setattr(spatial, "load_pois_for_province", lambda province: sites)
    assert visitor_mix("Phayao", 19.17, 99.9, options) is None
    sites.append(dict(category="tourism", lat=19.17, lon=99.9))
    first = visitor_mix("Phayao", 19.17, 99.9, options)
    assert first["visitor_cars_daily"] == pytest.approx(1143551 / 365 * .1 * .7 / 2.5)
    sites.append(dict(category="tourism", lat=19.171, lon=99.9))
    assert visitor_mix("Phayao", 19.17, 99.9, options) == first
    assert visitor_mix("Phayao", 19.2, 99.9, options) is None


def test_published_lake_category(monkeypatch):
    from th_evi import spatial
    from th_evi.tourism import catchments
    monkeypatch.setattr(spatial, "_has_published_database_release", lambda province: True)
    monkeypatch.setattr(spatial, "_load_db_pois_for_province", lambda province: [
        dict(poi_id="kwan_phayao_lakefront", category="recreation", lat=19.17, lon=99.9, name="Lake")])
    spatial.load_pois_for_province.cache_clear()
    try:
        assert any(s["name"] == "Lake" for s in catchments("Phayao"))
    finally:
        spatial.load_pois_for_province.cache_clear()


def test_origin_and_access():
    m = estimate(origin_weights={"เชียงใหม่": 1})["assumptions"]["tourism"]
    assert m["traveller_bev_share"] == pytest.approx(18190 / 462249)
    assert m["origins"][0]["km"] == 149.6
    assert m["arrival_soc"] == pytest.approx(.9 - 149.6 * .18 / 60)
    def amount(**opts):
        return estimate(**opts)["scenarios"][0]["estimated_charging_visits_per_day"]
    assert amount(access_mode="one") < amount() < amount(access_mode="both")
    assert amount(overlap=0) > amount()
    share = estimate(area_share=0)["scenarios"][0]["choice_share"]
    assert amount(area_share=0) == pytest.approx(15385 * .5 * (610 / 51745) * .08 * share * .97)
    assert amount(access_mode="detour", detour_km=5) < amount(access_mode="detour", detour_km=.5)


def test_seasonality():
    from th_evi.visitor_travel import day_types
    from th_evi.api import VisitorOptions
    for year in [2026, 2028]:
        d = day_types(year, VisitorOptions().model_dump())
        days = 366 if year == 2028 else 365
        assert sum(p["days"] for p in d.values()) == days
        assert sum(p["days"] * p["factor"] for p in d.values()) == pytest.approx(days)
    row = estimate()["scenarios"][0]
    periods = row["day_types"]
    assert periods["festival"]["visits"] > periods["holiday"]["visits"] > periods["weekday"]["visits"]
    assert sum(p["days"] * p["visits"] for p in periods.values()) / 365 == pytest.approx(row["estimated_charging_visits_per_day"])


def test_reference_annual_total_preserved():
    from th_evi.tourism import apply_mix
    from th_evi.api import VisitorOptions
    v = dict(province="Phayao", lat=19.166897, lon=99.910588, year=2026, station=station, scenarios=[{}])
    result = dict(method="observed_station_transfer_v1", assumptions=dict(average_session_kwh=30),
                  scenarios=[dict(estimated_charging_visits_per_day=10, potential_charging_visits_per_day=10,
                                  accounting=dict(inferred_choice_pool_connector_kwh_per_day=1200))])
    r = apply_mix(result, v, VisitorOptions().model_dump())["scenarios"][0]
    assert r["estimated_charging_visits_per_day"] == pytest.approx(10)
    assert r["tourist_visits"] > 0
    assert r["accounting"]["proposed_station_served"] == pytest.approx(300)


def test_all_active_tourism_pois():
    from th_evi.api import VisitorOptions
    from th_evi.constants import canonical_province_name
    from th_evi.spatial import SLUG_TO_CANONICAL_PROVINCE
    from th_evi.tourism import visitor_mix, catchments
    from th_evi.visitor_travel import travel
    options = VisitorOptions().model_dump()
    n = 0
    for province in set(SLUG_TO_CANONICAL_PROVINCE.values()):
        for site in catchments(province):
            coords = site["lat"], site["lon"]
            assert visitor_mix(province, *coords, options)["visitor_cars_daily"] > 0
            model = travel(canonical_province_name(province), *coords, options)
            assert len(model["origins"]) == 76
            assert sum(r["weight"] for r in model["origins"]) == pytest.approx(1)
            assert .15 - 1e-9 <= model["arrival_soc"] <= .9
            n += 1
    assert n > 0
