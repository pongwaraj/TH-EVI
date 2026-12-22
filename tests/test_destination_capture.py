import pytest
from th_evi.api import DestinationOptions
from th_evi.market import destination_trial
from test_market import estimate
from test_competitor_sensitivity import split_request
from types import SimpleNamespace

trial = dict(venue="cafe", arrivals=1000, car_share=.8, persons_per_car=2, bev_share=.05,
             charge_probability=.2, capture=.5, overlap=.25, dwell_minutes=45)


def test_destination_is_independent():
    market = estimate(destination=trial)
    d = market.pop("destination_comparison")
    assert market == estimate()
    assert (d["cars"],d["bev"],d["attempts"],d["duplicate"]) == (400,20,2,.5)
    assert d["extra_visits"] == pytest.approx(1.5*.97)
    assert d["station_visits"] == pytest.approx(market["station_visits"]+d["extra_visits"])
    assert d["extra_kwh"] == pytest.approx(d["extra_visits"]*30)
    assert not d["validated"]


@pytest.mark.parametrize("update", [dict(overlap=1),dict(capture=0),dict(arrivals=0),
                                     dict(dwell_minutes=34),dict(dwell_minutes=0)])
def test_no_increment(update):
    m = estimate(destination={**trial,**update})
    assert m["destination_comparison"]["station_visits"] == m["station_visits"]


def test_shared_power_and_peak_capacity():
    station = SimpleNamespace(guns=2, total_site_kw=60, mean_active_kw=60,
        plug_overhead_minutes=5, availability=1, operating_hours=2, demand_in_open_hours_share=1)
    calendar = {(1,"weekday"):dict(days=1,factor=0), (2,"weekday"):dict(days=1,factor=2)}
    def run(minutes):
        return destination_trial(dict(trial, dwell_minutes=minutes, arrivals=10000),
                                 station,30,1,0,0,2,4,calendar)
    assert run(45)["available_kwh"] == 20
    assert run(45)["extra_visits"] == 0
    assert run(65)["extra_visits"] == pytest.approx(240/65/2)
    assert run(120)["extra_visits"] == 1


def test_reject_bad_input_and_segmented_market():
    for update in [dict(capture=1.1),dict(persons_per_car=0),dict(overlap=None),dict(arrivals=-1)]:
        with pytest.raises(ValueError):
            DestinationOptions(**{**trial,**update})
    assert split_request(market=dict(destination=trial)).status_code == 422
