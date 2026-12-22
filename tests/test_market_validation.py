import pytest

from th_evi.market import calibration
from th_evi.market_validation import cross_site, errors, future_means
from test_market import estimate


def test_absolute_errors_do_not_cancel():
    assert errors([0,4], [2,2]) == dict(n=2, mae=2, bias=0, wape_pct=100)
    assert errors([0], [1])["wape_pct"] is None
    for actual, predicted in [([], []), ([1], []), ([-2],[2]), ([1],[float("nan")])]:
        with pytest.raises(ValueError):
            errors(actual, predicted)


def test_holdout_uses_only_future_calendar_days():
    row = dict(station_id="x", calendar_days=21, meaningful_orders=28,
               analysis_window={"from":"2026-10-23", "to":"2026-11-12"})
    train = {"x":(30,1,14,14)}
    assert future_means([row],train) == {"x":2}
    for update in [dict(calendar_days=20),dict(meaningful_orders=12),
                   dict(analysis_window={"from":"2026-10-22","to":"2026-11-12"})]:
        with pytest.raises(ValueError):
            future_means([{**row, **update}],train)


def test_validation_scope():
    ref = calibration()
    daily = ref["daily_holdout"]
    assert daily["n"] == 14
    assert daily["bias"] == pytest.approx(ref["holdout_prediction"]-ref["holdout_actual"])
    assert daily["mae"] > abs(daily["bias"])
    check = cross_site()
    assert check["available"] and not check["phayao_validated"]
    for scores in check["scores"].values():
        assert len(scores) == 3
        assert all(m["n"] == 2 and m["mae"] >= abs(m["bias"]) for m in scores)
    assert check["scores"]["baseline"][0] != check["scores"]["baseline"][2]


@pytest.mark.parametrize("i",range(3))
def test_pin_sensitivity_matches_independent_run(i):
    market = estimate(transfer=i/2)
    values = market["transfer_sensitivity"]
    assert market["no_transfer"] == pytest.approx(values[0])
    assert market["station_visits"] == pytest.approx(values[i])
    assert values[0] < values[1] < values[2]
