from dataclasses import replace
import pytest

from th_evi.api import SiteDemandPreviewRequest, charging_site_preview
from th_evi.site_demand import ProposedStation
from th_evi.traffic_preview import queue, sizing

station = ProposedStation(4, 240, 120, 24, .97, 60, 5, 1)


def estimate(at=station, lat=19.166897, lon=99.910588, energy=None):
    return charging_site_preview(SiteDemandPreviewRequest(
        province="Phayao", lat=lat, lon=lon, year=2026, station=vars(at),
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
    assert row["tourism_delta"] == pytest.approx(row["tourist_visits"] * (1 - .08 / .2))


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
