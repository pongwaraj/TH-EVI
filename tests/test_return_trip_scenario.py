from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from th_evi.api import VisitorOptions
from th_evi.return_trip import return_trip
from th_evi.visitor_travel import arrival


def simulate(**options):
    opts = VisitorOptions(model_return=True, **options).model_dump()
    soc, rate = arrival(150, opts)
    record = dict(km=150, arrival_soc=soc, probability=rate, weight=1, bev_share=.03)
    mix = dict(charge_rate=rate, traveller_bev_share=.03, origins=[record])
    return_trip(mix, opts, SimpleNamespace(mean_active_kw=60, plug_overhead_minutes=5))
    return mix


def test_return_gap_counts_only_remaining_travellers():
    mix = simulate(overnight_share=0)
    assert mix["origins"][0]["return_gap_kwh"] == pytest.approx(9)
    assert mix["arrival_charge_rate"] == pytest.approx(.4)
    assert mix["charge_rate"] == pytest.approx(.7)
    assert simulate(return_capture=1, overnight_share=0)["charge_rate"] == pytest.approx(1)


def test_time_and_nearby_alternative():
    for args in (dict(day_dwell_minutes=13), dict(next_stop_km=100)):
        assert simulate(overnight_share=0, **args)["charge_rate"] == pytest.approx(.4)
    assert simulate(overnight_share=0, day_dwell_minutes=14)["charge_rate"] == pytest.approx(.7)


def test_overnight_substitution_does_not_add_cars():
    assert simulate(overnight_share=1, hotel_substitution=1)["charge_rate"] == 0
    mix = simulate()
    assert mix["charge_rate"] == pytest.approx(.7 * .7 + .3 * .5 * .7)
    assert mix["day_charge_contribution"] + mix["overnight_charge_contribution"] == mix["charge_rate"]


def test_defaults_and_bounds():
    assert not VisitorOptions().model_return
    for args in (dict(overnight_share=1.1), dict(next_stop_km=0), dict(day_dwell_minutes=-1)):
        with pytest.raises(ValidationError):
            VisitorOptions(**args)
