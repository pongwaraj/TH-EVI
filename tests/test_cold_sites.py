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
