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
    assert visits == pytest.approx(15385 * .5 * result["assumptions"]["fleet_share"]
                                   * .08 * row["choice_share"] * .97)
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
