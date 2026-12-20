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


def test_venue_temporal_holdout_and_missing_peers():
    from th_evi.demand_calibration import VENUES, by_venue
    expected = {"tce_office": 2.03, "tce_ev_grand_siri": 14.38, "tce_ev_meta_mall": 45.43}
    observed = {"tce_office": 4, "tce_ev_grand_siri": 123, "tce_ev_meta_mall": 337}
    for name, (kw, net, _, _) in TRAIN.items():
        group, _, lat, lon = VENUES[name]
        config = curve("Chiang Mai", 2026, net, lat, lon)
        assert config["group"] == group
        adjusted = by_venue(net, kw, group)
        assert adjusted == expected[name]
        actual = observed[name] / 7
        assert abs(adjusted - actual) < abs(calibrated(net, kw) - actual)
        remaining = {k: v for k, v in TRAIN.items() if k != name}
        assert by_venue(net, kw, group, remaining) == calibrated(net, kw, fit(remaining.values()))


def test_venue_detection_and_fallback():
    from th_evi.demand_calibration import by_venue, infer_group
    apt = dict(category="apartment", distance_km=.01)
    mall = dict(category="community_mall", distance_km=.03)
    assert infer_group(18.8, 99, [apt]) == "residential"
    assert infer_group(18.8, 99, [mall]) == "mall"
    assert infer_group(18.8, 99, [apt, mall]) == "power"
    assert infer_group(18.8, 99, [dict(apt, distance_km=.1)]) == "power"
    for group in ("power", "tourism", "road"):
        assert by_venue(21.7, 120, group) == calibrated(21.7, 120)
