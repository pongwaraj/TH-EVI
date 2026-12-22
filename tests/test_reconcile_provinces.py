import pytest
from scripts import reconcile_provinces as sync


def test_keys_distinguish_provinces_and_reject_duplicates():
    row = dict(province="Nan", poi_id="mall")
    model = sync.db.POIReference
    assert len(sync.index(model, [row, dict(row, province="Phrae")])) == 2
    with pytest.raises(ValueError, match="Duplicate"):
        sync.index(model, [row, row])


def test_fang_only_replaces_the_provisional_equipment():
    row = dict(station_id="pea_volta_fang", active=True, verification_status="verified",
               updated_by="charging_pilot_evidence_backfill", status="private",
               power_summary="Interim modeling assumption: 1 DC gun at 50 kW pending in-app audit",
               gun_count=1, max_kw=50)
    repaired = sync.restore_operator_evidence(row)
    assert (repaired["max_kw"], repaired["gun_count"], repaired["status"]) == (26, 1, "private")
    assert sync.restore_operator_evidence(repaired) == repaired
    for changes in (dict(active=False), dict(updated_by="operator"), dict(max_kw=120)):
        edited = dict(row, **changes)
        assert sync.restore_operator_evidence(edited) == edited


def test_local_only_unverified_row_cannot_be_published(monkeypatch):
    monkeypatch.setattr(sync.spatial, "load_pois_for_province", lambda province: [])
    with pytest.raises(ValueError, match="No bundled evidence"):
        sync.supplement(sync.db.POIReference, {("Nan", "unknown"): {}}, {})
