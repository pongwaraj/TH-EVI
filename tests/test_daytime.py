import pytest
from test_competitor_sensitivity import split_request
from test_market import estimate
from th_evi.market import daytime_trial

trial = dict(weekday_share=.25, bev_share=.04, charge_probability=.08)


def test_replace_only_accessible_transit_after_overlap():
    def run(**options):
        return split_request(market=dict(transit_only=True, **options),
                             pin_traffic=dict(full_days=2, total=20000, accessible=8000)).json()
    base = run()
    result = run(daytime=trial)
    a = result["assumptions"]
    m = result["scenarios"][0]["market"]
    d = m.pop("daytime_comparison")
    assert result["scenarios"] == base["scenarios"]
    assert not d["validated"]
    trips = a["tourism"]["remaining_road_cars"]*.3*.4*.25
    assert d["weekday_trips"] == pytest.approx(trips)
    weight = d["weekdays"]/365
    assert 0 < weight < 1
    assert d["daytime_visits"] == pytest.approx(trips*.04*.08*weight)
    assert d["replaced_visits"] == pytest.approx(m["through_visits"]*.25*weight)
    assert d["market_visits"] == pytest.approx(
        m["rings"][-1]["market_visits"]-d["replaced_visits"]+d["daytime_visits"])
    for key in ("holiday", "festival"):
        assert d["day_types"][key] == m["day_types"][key]


@pytest.mark.parametrize("share,road", [(0,1),(1,0)])
def test_no_replacement(share, road):
    m = estimate(daytime=dict(trial,weekday_share=share), through_share=road)
    d = m["daytime_comparison"]
    assert d["station_visits"] == pytest.approx(m["station_visits"])
    assert d["market_visits"] == pytest.approx(m["rings"][-1]["market_visits"])


def test_capacity_before_averaging():
    ring = dict(resident_captured=1, market_visits=5)
    calendar = dict(weekday=dict(days=1,factor=1),holiday=dict(days=1,factor=1))
    d = daytime_trial(trial, 100000, 1, 0, ring, 1, 1, 4, calendar)
    assert d["station_visits"] == 3


def test_invalid_input():
    assert split_request(market=dict(daytime=dict(trial,weekday_share=1.1))).status_code == 422
