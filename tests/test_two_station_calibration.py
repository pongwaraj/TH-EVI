from copy import deepcopy

import pytest

from th_evi.site_demand import fit_secondary_reference, transfer_site_demand, ProposedStation


def test_two_anchors_reconstruct_without_adding_two_markets():
    observation = dict(start_date="2026-07-01", end_date="2026-09-30",
                       connector_kwh_per_calendar_day=1000)
    secondary = dict(station_id="hub", typical_visits_per_day=100, assumed_session_kwh=30,
                     peak_visits_per_day_context_only=300)
    args = dict(lat=18.8, lon=99, year=2026,
                points=[dict(lat=18.8, lon=99, demand_score=10)],
                competitors=[dict(station_id=s, lat=18.8, lon=99,
                                  connector_summary="DC CCS2", guns=1, max_kw=120)
                             for s in ("meta", "hub")],
                reference_station_id="meta", observation=observation,
                station=ProposedStation(1, 120, 120, 24, 1, 60, 0, 1),
                average_session_kwh=30, kernel_radius_km=5, outside_option_weight=1,
                scenarios=[dict(name="base", relative_access_attractiveness=1, market_multiplier=1)],
                secondary_reference=secondary)
    z = transfer_site_demand(**args)
    fit = z["reference_calibration"]
    assert fit["secondary_utility_multiplier"] == pytest.approx(3)
    assert fit["primary_reconstructed_kwh_per_day"] == pytest.approx(1000)
    assert fit["secondary_reconstructed_visits_per_day"] == pytest.approx(100)
    assert fit["independent_validation"] is False
    row = z["scenarios"][0]
    assert row["site_served_connector_kwh_per_day"] == pytest.approx(5000/6)
    account = row["accounting"]
    assert account["inferred_choice_pool_connector_kwh_per_day"] == pytest.approx(5000)
    assert account["balance_error"] == pytest.approx(0, abs=1e-6)
    # A caller changes the candidate's energy per visit, never the fitted market.
    energy = transfer_site_demand(**{**args, "average_session_kwh": 20})
    assert energy["reference_calibration"] == fit
    assert energy["scenarios"][0]["site_served_connector_kwh_per_day"] == row["site_served_connector_kwh_per_day"]
    peak = deepcopy(args)
    peak["secondary_reference"]["peak_visits_per_day_context_only"] = 9999
    assert transfer_site_demand(**peak)["scenarios"] == z["scenarios"]


def test_fit_requires_secondary_support_and_normalization_does_not_change_fit():
    secondary = dict(station_id="hub", typical_visits_per_day=130, assumed_session_kwh=30)
    obs = dict(connector_kwh_per_calendar_day=900)
    with pytest.raises(ValueError, match="missing or ineligible"):
        fit_secondary_reference([(1, 2, 1, 0)], obs, secondary, 1)
    a = fit_secondary_reference([(1, 2, 1, 1)], obs, secondary, 1)
    b = fit_secondary_reference([(.5, 2, 1, 1), (.5, 2, 1, 1)], obs, secondary, 1)
    assert a == b
