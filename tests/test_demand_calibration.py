import pytest

from th_evi.demand_calibration import TRAIN, calibrated, curve, fit


def test_scope_and_boundaries():
    assert curve("Phayao", 2026, 12) is None
    assert curve("Chiang Mai", 2027, 12) is None
    assert curve("Chiang Mai", 2026, 0) is None
    assert calibrated(12, 29) is None
    assert calibrated(12, 721) is None
    assert calibrated(0, 120) == 0
    assert calibrated(12, 30) < calibrated(12, 120) < calibrated(12, 720)


def test_temporal_and_station_holdouts():
    # Full week Nov 6–12, never used to fit the coefficients.
    observed = {"tce_office": 4, "tce_ev_grand_siri": 123, "tce_ev_meta_mall": 337}
    errors = [0., 0., 0.]
    for name, (kw, net, _, _) in TRAIN.items():
        unseen = fit(row for key, row in TRAIN.items() if key != name)
        estimates = [net, calibrated(net, kw), calibrated(net, kw, unseen)]
        for i, value in enumerate(estimates):
            errors[i] += abs(value - observed[name] / 7) / len(TRAIN)
    assert errors == pytest.approx([14.33333, 4.29762, 6.49238], abs=.00001)
