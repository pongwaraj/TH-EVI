from datetime import datetime
from types import SimpleNamespace

import pytest

from scripts.reconcile_meta_mall import IDS, changes, desired, sources
from th_evi.competition import competitor_evidence
from th_evi.market import calibration


def test_reviewed_meta_market():
    rows = sources()
    assert set(rows) == IDS
    for row in rows.values():
        assert desired(row)["dc_fast"]
    for station in ("super_ev_hub_cultural_center", "fair_super_charge_greenbus"):
        data = desired(rows[station])
        assert data["max_kw"] is None
        assert data["total_site_kw"] == 720
    ref = calibration()
    assert (ref["rivals_5km"], ref["rivals_10km"]) == (13, 39)
    assert ref["multiplier"] == pytest.approx(15.94509856)


def test_repair_is_idempotent_and_protects_manual_changes():
    key = "pea_volta_bangchak_superhighway"
    source = sources()[key]
    record = SimpleNamespace(station_id=key, active=True, status=None, updated_by="ingest",
                             updated_at=datetime(2026, 6, 9), **desired(source))
    assert record.connector_summary.startswith("2 CCS2")
    assert record.gun_count == 4
    assert changes(record, source) == {}
    record.power_summary = "Conservative modeling assumption"
    assert not competitor_evidence(vars(record))["direct_dc_eligible"]
    assert "power_summary" in changes(record, source)
    record.updated_by = "operator"
    with pytest.raises(ValueError):
        changes(record, source)
    record.active = False
    with pytest.raises(ValueError):
        changes(record, source)
