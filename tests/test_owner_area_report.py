from pathlib import Path
from zipfile import ZipFile

import pytest

from th_evi.owner_area_report import (
    OwnerAreaReportRequest,
    _projection_rows,
    _report_station_spec,
    _choose_tile_zoom,
    create_owner_area_analysis_pdf,
    create_owner_area_analysis_report,
)


@pytest.fixture
def report_forecast_fixture(monkeypatch):
    """Rendering tests use an explicit test forecast, not live screening values."""
    import th_evi.spatial as spatial
    import th_evi.heatmap as heatmap
    import th_evi.owner_area_report as reports

    def forecast(**kwargs):
        return {"year": kwargs["year"], "net_sessions_per_day": 25.0,
                "gross_area_demand_sessions": 30.0, "competitor_penalty_sessions": 5.0,
                "daily_kwh": 25 * kwargs["avg_kwh_per_session"], "location_type": "community",
                "eligibility_status": "eligible", "eligibility_reason": "test fixture",
                "confidence": "medium", "aadt_used": 5000, "forecast_available": True,
                "top_pois": [], "top_competitors": [], "top_business_areas": [],
                "top_zones": [], "top_districts": [], "warnings": []}

    def no_tiles(*args):
        raise RuntimeError("Offline image test")

    monkeypatch.setattr(spatial, "analyze_click_location", forecast)
    monkeypatch.setattr(reports, "_render_context_map_with_tiles", no_tiles)
    monkeypatch.setattr(reports, "_render_heatmap_with_tiles", no_tiles)
    monkeypatch.setattr(reports, "_build_map_features", lambda req, first: [
        {"kind": "site", "lat": req.lat, "lon": req.lon, "name": "test site"}])
    monkeypatch.setattr(heatmap, "generate_province_heatmap", lambda *args, **kwargs: {
        "points": [{"lat": 18.902150, "lon": 98.948371, "intensity": 0.7}],
        "lat_step_deg": 0.005, "lon_step_deg": 0.005})


@pytest.mark.parametrize("sessions", [None, 24.2])
def test_screening_or_conditional_estimate_cannot_become_financial_projection(monkeypatch, sessions):
    import th_evi.spatial as spatial

    monkeypatch.setattr(spatial, "analyze_click_location", lambda **kwargs: {
        "forecast_available": False, "estimate_available": True,
        "net_sessions_per_day": sessions, "daily_kwh": 500,
    })
    with pytest.raises(ValueError, match="screening-only"):
        _projection_rows(OwnerAreaReportRequest("test", "Chiang Mai", 18.8, 99))


def test_report_uses_station_spec_to_cap_served_sessions(monkeypatch):
    import th_evi.spatial as spatial

    monkeypatch.setattr(
        spatial,
        "analyze_click_location",
        lambda **kwargs: {
            "net_sessions_per_day": 100.0,
            "daily_kwh": 3500.0,
        },
    )
    request = OwnerAreaReportRequest(
        site_name="Capacity test",
        province="Chiang Mai",
        lat=18.8,
        lon=98.9,
        start_year=2026,
        end_year=2026,
        station_guns=2,
        station_total_site_kw=60.0,
        station_max_kw_per_gun=30.0,
    )

    row = _projection_rows(request)[0]

    assert row["served_sessions_per_day"] < row["net_sessions_per_day"]
    assert row["served_sessions_per_day"] == row["service_capacity_sessions_per_day"]
    assert row["capacity_limited"] is True


def test_report_parses_legacy_recommended_spec():
    request = OwnerAreaReportRequest(
        site_name="Legacy spec",
        province="Chiang Mai",
        lat=18.8,
        lon=98.9,
        recommended_spec="180 kW | 2 ตู้ | 4 ช่องจอด",
    )

    spec = _report_station_spec(request)

    assert spec.guns == 4
    assert spec.total_site_kw == 360
    assert spec.max_kw_per_gun == 180


def test_owner_area_report_includes_generated_map_image(tmp_path, monkeypatch, report_forecast_fixture):
    import th_evi.owner_area_report as owner_report

    monkeypatch.setattr(owner_report, "REPORT_OUTPUT_DIR", tmp_path)

    report_path = create_owner_area_analysis_report(
        OwnerAreaReportRequest(
            site_name="The Kad Farang Mae Rim",
            province="Chiang Mai",
            lat=18.902150,
            lon=98.948371,
            report_type="owner-area-analysis",
            recommended_spec="180 kW | 2 ตู้ | 4 ช่องจอด",
        )
    )

    assert report_path.exists()
    png_files = list(tmp_path.glob("*.png"))
    assert len(png_files) >= 2

    with ZipFile(report_path) as zf:
        names = zf.namelist()
        media_files = [name for name in names if name.startswith("word/media/")]
        assert len(media_files) >= 2


def test_owner_area_report_generates_pdf(tmp_path, monkeypatch, report_forecast_fixture):
    import th_evi.owner_area_report as owner_report

    monkeypatch.setattr(owner_report, "REPORT_OUTPUT_DIR", tmp_path)

    pdf_path = create_owner_area_analysis_pdf(
        OwnerAreaReportRequest(
            site_name="The Kad Farang Mae Rim",
            province="Chiang Mai",
            lat=18.902150,
            lon=98.948371,
            report_type="owner-area-analysis",
            recommended_spec="180 kW | 2 ตู้ | 4 ช่องจอด",
        )
    )

    assert pdf_path.exists()
    assert pdf_path.suffix == ".pdf"
    assert pdf_path.read_bytes().startswith(b"%PDF")


def test_choose_tile_zoom_steps_down_when_bounds_are_large():
    zoom = _choose_tile_zoom(
        lat_min=18.81215,
        lat_max=18.99215,
        lon_min=98.858371,
        lon_max=99.038371,
        preferred_zoom=14,
        min_zoom=11,
        max_tiles=24,
    )
    assert zoom < 14
    assert zoom >= 11


def test_market_report_balances_all_years(monkeypatch):
    import th_evi.spatial as spatial
    monkeypatch.setattr(spatial, "_post_json", lambda *args: {"elements": []})
    req = OwnerAreaReportRequest("ตลาดสดแม่ทองคำ", "Phayao", 19.138762, 99.911385,
                                 recommended_spec="30 kW | 1 หัวชาร์จ")
    assert _report_station_spec(req).guns == 1
    rows = _projection_rows(req)
    assert rows[0]["traffic_metric"][0] == "ฐานจราจรสมมติ"
    assert len(rows[0]["competition_rows"]) == 6
    for row in rows:
        allocated = sum(c["allocated_sessions"] for c in row["competition_rows"])
        assert allocated == pytest.approx(row["competitor_penalty_sessions"])
        assert allocated + row["net_sessions_per_day"] == pytest.approx(row["gross_area_demand_sessions"])
        assert row["daily_kwh"] == pytest.approx(row["served_sessions_per_day"] * 35)


def test_competition_grouping_and_duplicate_ids():
    from th_evi.spatial import competitor_penalty_field
    from th_evi.owner_area_report import _competition_rows
    stations = [dict(station_id=str(i), lat=19, lon=99) for i in range(8)]
    assert competitor_penalty_field(19, 99, stations) == competitor_penalty_field(
        19, 99, stations + stations)
    rows = _competition_rows(dict(competition_weights=[{"sessions": 1}] * 8,
                                  competitor_penalty_sessions=5.1))
    assert len(rows) == 6
    assert sum(row["allocated_sessions"] for row in rows) == pytest.approx(5.1)


def test_market_choice_fixed_pool_and_dwell(monkeypatch):
    from dataclasses import replace
    from th_evi import spatial, owner_area_report as reports
    monkeypatch.setattr(spatial, "_post_json", lambda *args: {"elements": []})
    req = OwnerAreaReportRequest("ตลาดสดแม่ทองคำ", "Phayao", 19.138762, 99.911385,
                                 recommended_spec="30 kW | 1 หัวชาร์จ", end_year=2026)
    base = _projection_rows(req)[0]
    for minutes in (20, 30, 45):
        case = replace(req, dwell_minutes=minutes)
        choices = reports.compare_market_chargers(case, base)
        assert choices == reports.compare_market_chargers(case, dict(base, net_sessions_per_day=1))
        assert choices[0]["periods"][0]["busy"] > choices[0]["periods"][1]["busy"]
        assert choices[1]["periods"][0]["busy"] < choices[0]["periods"][0]["busy"]
        for c in choices:
            spec = f"{c['kw']} kW | {c['ports']} หัวชาร์จ"
            row = _projection_rows(replace(case, recommended_spec=spec))[0]
            assert row["served_sessions_per_day"] == c["served"]
            assert sum(x["allocated_sessions"] for x in row["competition_rows"]) + c["preferred"] == pytest.approx(base["gross_area_demand_sessions"])
            assert c["energy"] <= min(35, c["kw"] * minutes / 60) + .005
            assert sum(c["allocations"]) + c["preferred"] == pytest.approx(14.4, abs=.051)
        if minutes == 30:
            assert 15 < choices[1]["energy"] < 30
        if minutes == 45:
            assert choices[-1]["served"] == choices[-2]["served"]
    short = _projection_rows(replace(case, station_operating_hours=2))[0]
    assert short["capacity_limited"]
    assert short["served_sessions_per_day"] < short["net_sessions_per_day"]

    observed = _projection_rows(replace(case, observed_market_sessions=20))[0]
    assert observed["gross_area_demand_sessions"] == 20
    rival = base["competition_weights"][0]["name"]
    priced = reports.compare_market_chargers(replace(case, market_rivals={rival: {"price_delta": 2}}), base)
    closed = reports.compare_market_chargers(replace(case, market_rivals={rival: {"access": 0}}), base)
    assert closed[0]["allocations"][0] == 0
    assert closed[0]["preferred"] > priced[0]["preferred"] > choices[0]["preferred"]

def test_meta_energy_is_optional_and_preserves_market_volume(monkeypatch):
    from dataclasses import replace
    from th_evi import spatial
    monkeypatch.setattr(spatial, "_post_json", lambda *args: {"elements": []})
    req = OwnerAreaReportRequest("ตลาดสดแม่ทองคำ", "Phayao", 19.138762, 99.911385,
                                 recommended_spec="120 kW | 2 หัวชาร์จ", end_year=2026, dwell_minutes=30)
    old = _projection_rows(req)[0]
    calibrated = _projection_rows(replace(req, use_meta_energy=True))[0]
    assert old["gross_area_demand_sessions"] == calibrated["gross_area_demand_sessions"]
    assert calibrated["market_choice"]["energy"] == pytest.approx(26.11)
    assert calibrated["daily_kwh"] < old["daily_kwh"]
    assert req.avg_kwh_per_session == 35


def test_order_distribution_market(monkeypatch):
    from th_evi import spatial
    from th_evi.market_choice import order_profile, order_energy
    monkeypatch.setattr(spatial, "_post_json", lambda *args: {"elements": []})
    data = order_profile()
    assert sum(data["hourly_starts"]) == sum(v[2] for v in data["kwh_mean_kw_count"]) == 840
    assert order_energy(60, .5) == pytest.approx(23.026, abs=.1)
    results = []
    for kw in (30, 60, 120, 180):
        req = OwnerAreaReportRequest("ตลาดสดแม่ทองคำ", "Phayao", 19.138762, 99.911385,
            recommended_spec=f"{kw} kW | {1 if kw == 30 else 2} หัวชาร์จ",
            dwell_minutes=30, use_order_profile=True, end_year=2026)
        row = _projection_rows(req)[0]
        assert row["gross_area_demand_sessions"] == 14.4
        assert row["market_choice"]["energy"] <= min(kw/2, 30.14)
        results.append(row["daily_kwh"])
    assert results[2] < results[3] < results[2]*1.05


@pytest.mark.parametrize("mode", ["single", "comparison"])
def test_online_market_options(tmp_path, monkeypatch, mode):
    from th_evi import spatial, executive_options, owner_area_report
    def offline(*args):
        raise OSError("offline")
    monkeypatch.setattr(spatial, "_post_json", lambda *args: {"elements": []})
    monkeypatch.setattr(executive_options, "base", offline)
    monkeypatch.setattr(owner_area_report, "REPORT_OUTPUT_DIR", tmp_path)
    req = OwnerAreaReportRequest("ตลาดสดแม่ทองคำ", "Phayao", 19.138762, 99.911385,
        recommended_spec="120 kW | 2 หัวชาร์จ", option_mode=mode, comparison_kw=60,
        dwell_minutes=30, use_order_profile=True)
    with ZipFile(create_owner_area_analysis_report(req)) as doc:
        xml = doc.read("word/document.xml").decode()
        assert "3,819" in xml and ("3,090" in xml) == (mode == "comparison")
        assert len([n for n in doc.namelist() if n.startswith("word/media/")]) == 3
    pdf = create_owner_area_analysis_pdf(req).read_bytes()
    assert pdf.startswith(b"%PDF") and pdf.count(b"/Type /Page\n") == 2

def test_phase61_market_control(monkeypatch):
    from th_evi import spatial, executive_options
    monkeypatch.setattr(spatial, "_post_json", lambda *args: {"elements": []})
    req = OwnerAreaReportRequest("ตลาดสดแม่ทองคำ (แม่ต๋ำ)", "Phayao", 19.138918, 99.911340,
        recommended_spec="120 kW | 2 หัวชาร์จ", option_mode="comparison", comparison_kw=60,
        dwell_minutes=30, use_order_profile=True)
    _, choices = executive_options.options(req)
    assert {c["kw"]: round(c["daily_kwh"] * 30) for c in choices} == {60: 3081, 120: 3807}
