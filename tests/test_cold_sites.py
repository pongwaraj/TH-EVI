from scripts.audit_cold_sites import observations, predict
from th_evi.market import cold_panel, panel_comparison
from copy import deepcopy
import pytest


def test_no_held_out_orders_in_fold():
    panel = cold_panel()
    rows = observations()
    raw = {k:v[1] for k,v in panel.items()}
    for key in rows:
        assert panel[key][2] == rows[key]["train"]
        baseline = predict(rows, raw, key)
        changed = deepcopy(rows)
        changed[key]["train"] = 999999
        for row in changed.values():
            row["test"] = 999999
        assert predict(changed, raw, key) == baseline


def test_coop_panel_is_separate_and_capped():
    out = panel_comparison(3.629727446,240,100)
    assert out["candidate"] == pytest.approx(12.8)
    assert sorted(out["leave_one_out"].values()) == [9.41,9.92,12.87]
    assert panel_comparison(3.629727446,240,5)["candidate"] == 5
    assert panel_comparison(3,800,100) is None


def test_segmented_replay_hides_target_and_all_test_orders():
    from scripts.audit_cold_sites import segmented_replay
    rows = observations()
    features = {k: dict(venue=r["venue"], kw=r["kw"], capacity=100,
                        sources=dict(resident=2., through=.3, visitor=.1, destination=0., airport=0.))
                for k,r in rows.items()}
    baseline = segmented_replay(rows, features)["sites"]
    for key in rows:
        changed = deepcopy(rows)
        changed[key]["train"] = 999999
        for r in changed.values():
            r["test"] = 999999
        result = segmented_replay(changed, features)["sites"][key]
        assert result["sources"] == baseline[key]["sources"]
        assert result["scenarios"] == baseline[key]["scenarios"]
        assert result["sources"]["through"] == .3
        assert result["same_venue_peers"] == 0


def test_segmented_destination_and_shared_capacity():
    from th_evi.demand_calibration import segmented_forecast
    site = dict(venue="residential", kw=120, capacity=100,
                sources=dict(resident=1., through=1., destination=1., visitor=1., airport=0.))
    refs = [dict(site, train=140)]
    housing = segmented_forecast(site, refs)
    mall = segmented_forecast(dict(site, venue="mall"), refs)
    assert housing["sources"]["destination"] > mall["sources"]["destination"] == 1
    assert housing["same_venue_peers"] == 1
    capped = segmented_forecast(dict(site, capacity=3), refs)
    assert sum(capped["sources"].values()) == pytest.approx(3)
    assert max(capped["scenarios"].values()) <= 3


def test_temporal_score_requires_coverage_and_excludes_test():
    from datetime import date, timedelta
    from scripts.audit_cold_sites import temporal_score
    start = date(2026, 9, 26)
    counts = {start+timedelta(days=i): 2 if i<60 else 7 for i in range(90)}
    assert temporal_score(counts, start, 1)["scores"]["station"]["daily_mae"] == 5
    counts[start+timedelta(days=60)] = 0
    assert temporal_score(counts, start, 1)["scores"]["station"]["prediction"] == 2
    del counts[start]
    assert temporal_score(counts, start, 1)["missing"] == [start.isoformat()]


def test_brief_forecast_provenance(monkeypatch):
    from types import SimpleNamespace
    from th_evi import analyst_forecast as af
    from th_evi.area_pdf import Pin
    from th_evi.area_returns import compare
    pin = Pin(province="Chiang Mai", lat=18.78, lon=98.99)
    def run(p, reference=None):
        return af.screen(SimpleNamespace(pin=p, cm=True, proposal=compare(p, reference)))
    def missing(*args):
        raise ValueError("outside")
    monkeypatch.setattr(af, "forecast", missing)
    assert run(pin)[0] == []
    assert run(pin, 51)[0] == [38.25, 51, 63.75]
    custom = Pin(**dict(province="Chiang Mai", lat=18.78, lon=98.99,
                        visits_low=0, visits=12, visits_best=20))
    targets, _, level = run(custom, 51)
    assert targets == [0,12,20] and "ไม่ได้ประเมิน" in level
    monkeypatch.setattr(af, "forecast", lambda *args: ((3,4,5), "test"))
    assert run(pin)[0] == (3,4,5)


def test_frozen_panel_reproduces_blind_baselines():
    from th_evi.analyst_forecast import PANEL
    from th_evi.demand_calibration import VENUES, TRAIN, segmented_forecast
    rows = {k:dict(kw=TRAIN[k][0], venue=VENUES[k][0], train=VENUES[k][1],
                   capacity=300, sources=dict(resident=l, through=r))
            for k,(l,r) in PANEL.items()}
    for key, expected in {"tce_office":1.90, "tce_ev_grand_siri":5.16,
                          "tce_ev_meta_mall":34.38}.items():
        result = segmented_forecast(rows[key], [r for k,r in rows.items() if k != key])
        assert result["prediction"] == expected
