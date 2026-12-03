from fastapi.testclient import TestClient

from th_evi.api import app
from th_evi.area_engine import use_pilot
from th_evi.spatial import load_competitors_for_province


def test_bang_talat_partial_coverage_is_not_a_site_forecast():
    for province in ("นนทบุรี", "Nonthaburi"):
        assert use_pilot(province)
        scoring = load_competitors_for_province(province, False)
        assert any(row["name"] == "โลตัส แจ้งวัฒนะ" for row in scoring)
        assert any(row["name"] == "Shell Pracha Chuen Bangkok 180 kW" for row in scoring)
        assert len({row["station_id"] for row in scoring}) == len(scoring)
        with TestClient(app) as client:
            response = client.get("/api/heatmap", params={"province": province, "year": 2026, "resolution_km": 1})
        assert response.status_code == 200
        metadata = response.json()["metadata"]
        assert metadata["forecast_available"] is False
        assert metadata["coverage_status"] == "partial_bang_talat_only_not_province_wide"
        assert metadata["station_calibration"] is None
        assert metadata["poi_count"] == 18
        assert metadata["directory_candidates_in_uncertainty_only"] is True


def test_unverified_station_only_changes_uncertainty_envelope():
    from th_evi.area_engine import allocate_support

    point = {"lat": 13.893777, "lon": 100.542966, "poi_score": 10}
    candidate = {"station_id": "candidate", "lat": 13.894, "lon": 100.543,
                 "connector_summary": "DC 2 heads", "max_kw": ""}
    without = allocate_support([point], [])['points'][0]
    with_candidate = allocate_support([point], [candidate])['points'][0]
    assert with_candidate['competition_score'] == without['competition_score']
    assert with_candidate['competition_score_bounds'][1] > without['competition_score_bounds'][1]
