import pytest
from pydantic import ValidationError
from th_evi.api import VisitorOptions
from th_evi.site_demand import ProposedStation
from th_evi.tourism import apply_mix
from th_evi.visitor_travel import leg_state

A = dict(weight=1, battery_kwh=40, start_soc=.7, stop_soc=.7, kwh_per_km=.16)
B = dict(weight=3, battery_kwh=80, start_soc=.95, stop_soc=.9, kwh_per_km=.2)


def run(profiles, months=None, hours=24):
    opts = VisitorOptions(model_return=True, trip_profiles=profiles, month_weights=months).model_dump()
    station = ProposedStation(1, 120, 120, hours, 1, 60, 0, 1)
    values = dict(province="พะเยา", lat=19.166897, lon=99.910588, year=2028,
                  station=station, scenarios=[dict(market_multiplier=1)])
    a = dict(average_session_kwh=30, pool=0, flow=0, fleet_share=.02, probability=.1, direction=.5)
    row = dict(choice_share=1, estimated_charging_visits_per_day=0)
    apply_mix(dict(method="traffic_scenario", assumptions=a, scenarios=[row]), values, opts)
    return a["tourism"], row


def test_weighted_probabilities_not_mean_battery():
    a, b, mixed = [run(p)[0] for p in ([A], [B], [A, B])]
    for k in ("charge_rate", "arrival_soc", "enroute_stops", "return_shortfall_share", "visitor_pool"):
        assert mixed[k] == pytest.approx(.25*a[k]+.75*b[k])
    assert len(mixed["origins"]) == 76
    assert mixed["visitor_cars_daily"] == a["visitor_cars_daily"]


def test_month_normalization_and_clipping():
    _, base = run([A, B])
    _, flat = run([A, B], [1]*12)
    _, peak = run([A, B], [0, 1]+[0]*10, .5)
    assert flat["estimated_charging_visits_per_day"] == pytest.approx(base["estimated_charging_visits_per_day"])
    assert peak["months"][2]["days"] == 29
    assert peak["capacity_limited"]
    for buckets in (peak["months"], peak["day_types"]):
        for key, target in (("potential", "potential_charging_visits_per_day"), ("visits", "estimated_charging_visits_per_day")):
            assert sum(r[key]*r["days"] for r in buckets.values())/366 == pytest.approx(peak[target])
    assert peak["estimated_charging_visits_per_day"] == pytest.approx(29/366)


def test_stops_and_bounds():
    opts = dict(A, charge_probability=.2)
    assert leg_state(137.5, opts)[2] == 0
    assert leg_state(275, opts)[2] == 1
    assert leg_state(276, opts)[2] == 2
    with pytest.raises(ValidationError):
        VisitorOptions(trip_profiles=[dict(A, stop_soc=.15)])
    with pytest.raises(ValueError):
        run([A], [0]*12)
