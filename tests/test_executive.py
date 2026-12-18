from base64 import b64encode
from datetime import datetime
from io import BytesIO

import pytest
from docx import Document
from fastapi.testclient import TestClient
from PIL import Image

from th_evi import executive
from th_evi.api import app
from th_evi.executive import Plan, project


def test_executive_pilot_checks_exact_support_and_keeps_scores_separate(monkeypatch):
    client = TestClient(app)
    location = dict(lat=18.800458, lon=98.969746, province="Chiang Mai")
    cell = dict(eligibility_status="outside_support")
    def pilot(lat, lon, province, year, scenario, mode, resolution):
        assert (scenario, mode, resolution) == ("base", "urban", .5)
        return cell
    monkeypatch.setattr(executive.area_engine, "analyze_area_cell", pilot)
    reply = client.post("/api/executive/analyze", json=location)
    assert reply.status_code == 422 and "Heat Map" in reply.json()["detail"]
    cell.update(eligibility_status="screening_only", cell_id="A", demand_score=.14,
                net_opportunity_score=.03, score_semantics="normalized_screening_share_percent",
                competition_unknown_count=5)
    monkeypatch.setattr(executive.spatial, "analyze_click_location", lambda *args, **kw: dict(
        eligibility_status="eligible", net_sessions_per_day=10, top_pois=[], aadt_source="location_type_default",
        aadt_used=5000, gross_area_demand_sessions=16, competitor_penalty_sessions=6))
    monkeypatch.setattr(executive.spatial, "load_competitors_for_province", lambda *args, **kw: [
        {**location, "total_site_kw":720, "guns":12, "connector_summary":"DC"}])
    result = client.post("/api/executive/analyze", json=location).json()
    assert result["screening"]["net"] == .03 and result["net"] == 10
    assert result["kwh"] == 27 and result["observed_energy"]
    assert result["stations"][0]["kw"] is None and result["stations"][0]["site_kw"] == 720
    assert result["aadt_source"] == "location_type_default"


def test_heatmap_coverage_checks_real_coordinate_sources(tmp_path, monkeypatch):
    from th_evi import spatial
    from th_evi.db import create_session_factory, POIReference
    from th_evi.heatmap import missing_heatmap_provinces

    monkeypatch.setattr(spatial, "DATA_DIR", tmp_path)
    (tmp_path / "poi_lampang_city_seed.csv").write_text("lat,lon\n18.2,99.5\n")
    (tmp_path / "district_nodes_tak.csv").write_text("lat,lon\n16.8,\n")
    (tmp_path / "hot_zones_phichit.csv").write_text("center_lat,center_lon\n16.4,100.3\n")
    (tmp_path / "aadt_tak_seed.csv").write_text("lat,lon\n16.8,99.1\n")
    with create_session_factory("sqlite:///:memory:")() as session:
        poi = POIReference(province="Tak", poi_id="test", name="test", category="mall",
                           lat=16.8, lon=99.1, active=False)
        session.add(poi)
        session.flush()
        gaps = missing_heatmap_provinces(session)
        assert "Lampang" not in gaps and "Phichit" not in gaps
        assert "Tak" in gaps
        poi.active = True
        session.flush()
        assert "Tak" not in missing_heatmap_provinces(session)


def test_coverage_failure_is_not_a_missing_province(monkeypatch):
    from th_evi import heatmap

    def unavailable(session):
        raise RuntimeError("reference service unavailable")

    monkeypatch.setattr(heatmap, "missing_heatmap_provinces", unavailable)
    resp = TestClient(app).get("/api/heatmap/coverage")
    assert resp.status_code == 503
    assert "missing" not in resp.json()


def test_reviewed_stations_use_dc_evidence_and_keep_unresolved_out_of_customer_tables():
    from th_evi.competition import competitor_evidence
    from th_evi import spatial

    rows = spatial.load_competitors_for_province("Chiang Mai", include_nationwide_kml=False)
    import json
    original = json.loads((spatial.DATA_DIR / "chiang_mai_competitor_review_20261213.json").read_text(encoding="utf8"))["stations"]
    reviewed = {r["station_id"]: r for r in rows if r.get("reviewed_on") and r["station_id"] in original}
    assert len(reviewed) == 29
    assert sum(r["kind"] == "dc" for r in reviewed.values()) == 16
    for row in reviewed.values():
        assert competitor_evidence(row)["direct_dc_eligible"] == (row["kind"] == "dc")
    pea = reviewed["pea_volta_doi_saket"]
    evidence = competitor_evidence(pea)
    assert evidence["guns"] == 4 and evidence["compatible_guns"] == 2
    _, sites, _ = spatial.competitor_penalty_field(float(pea["lat"]), float(pea["lon"]), [pea])
    assert sites[0]["guns"] == 2
    assert competitor_evidence(reviewed["altervim_lotus_khamtieng"])["price_per_kwh"] == 7.5


def test_render_layout_invariants():
    from collections import Counter
    from th_evi.station_illustration import layout_for

    for cabinets in range(1, 13):
        for bays in range(1, min(12, 24 // cabinets) + 1):
            layout = layout_for(Plan(demand=25, cabinets=cabinets, kw=120, bays_per_unit=bays))
            parts = list(layout.parts())
            counts = Counter(name for name, _, _ in parts)
            assert counts == {"bay": cabinets * bays, "charger": cabinets,
                              "fire": (cabinets + 1)//2, layout.mount: 1}
            assert len(set(parts)) == len(parts)


@pytest.mark.parametrize("count,kw,style,fires", [(1,120,"single",1),(2,120,"pair",1),
                                                   (5,120,"ground",3),(12,240,"ground",6)])
def test_station_preview(count, kw, style, fires):
    client = TestClient(app)
    plan = dict(demand=35, kw=kw, cabinets=count)
    data = client.post("/api/executive/preview", json=plan).json()
    info = data["illustration"]
    assert info["mount"] == style and info["fire_cabinets"] == fires
    assert "kVA" not in info["transformer"]
    response = client.get(info["url"])
    assert response.headers["content-type"] == "image/png"
    picture = Image.open(BytesIO(response.content))
    assert picture.mode == "RGBA" and picture.getpixel((0, 0))[3] == 0
    assert picture.width <= 2060 and picture.height <= 1356
    assert picture.getbbox() is not None
    custom = client.post("/api/executive/preview", json={**plan,"mount":"pair","transformer_kva":1000}).json()
    assert custom["illustration"]["mount"] == "pair"
    assert "1,000 kVA" in custom["illustration"]["transformer"]
    for key in ("totals","rows","payback","power","bays"):
        assert data[key] == custom[key]


def test_invalid_station_parameters():
    client = TestClient(app)
    assert client.get("/api/executive/station.png?cabinets=9&bays_per_unit=3&mount=pair").status_code == 422
    assert client.get("/api/executive/station.png?cabinets=2&bays_per_unit=2&mount=other").status_code == 422
    plan = dict(demand=30, cabinets=2, kw=120, transformer_kva=-1)
    assert client.post("/api/executive/preview", json=plan).status_code == 422


def test_r7f2_matches_original_when_not_capped():
    out = project(Plan(demand=35, cabinets=2, kw=180, limit_capacity=False))
    assert out["rows"][0] == [1, "35.0", 408800, 3229520, 1841644, -3058356]
    assert out["totals"] == ["รวม", "—", 8300160, 65571264, 37392221, 32492221]
    assert (out["months"], out["payback_year"]) == (29, 3)
    assert out["constrained_year"] == 8


def test_capped_cash_flow_and_station_sizing():
    out = project(Plan(demand=35, cabinets=2, kw=180))
    assert (out["power"], out["bays"], out["capacity"]) == (360, 4, 88)
    assert out["rows"][7][1] == "88.0"
    assert out["rows"][9][3] == 88 * 32 * 365 * 7.9
    assert out["totals"][3] < 65571264
    small = project(Plan(demand=100, cabinets=1, kw=30, bays_per_unit=2))
    assert small["rows"][0][2] == round(24 * 30 * .95 * .85 * 365)
    rec = small["recommendation"]
    assert rec["cabinet_count"] == 1 and rec["recommended_ports"] == 12
    assert small["bays"] == 2


def test_zero_demand_and_costs_can_prevent_payback():
    out = project(Plan(demand=0, cabinets=2, kw=120, fixed=30000))
    assert out["payback_year"] is None
    assert out["totals"][-1] == -5200000
    loss = project(Plan(demand=50, cabinets=2, kw=120, gp=5))
    assert loss["months"] is None and loss["rows"][0][-2] < 0
    exact = project(Plan(demand=1, cabinets=1, kw=60, kwh=1, price=2, cost=1, platform=0,
                         capex=365, growth=0))
    assert exact["payback_year"] == 1 and exact["months"] == 12


@pytest.mark.parametrize("bad", [{"bays_per_unit":0}, {"kw":-1}, {"demand":-1}, {"cabinets":1.5},
                                 {"bays_per_unit":6, "cabinets":5}, {"price":"NaN"}])
def test_bad_input(bad):
    resp = TestClient(app).post("/api/executive/preview", json={"demand":20,"kw":120,"cabinets":2,**bad})
    assert resp.status_code == 422


def test_executive_location_and_download(monkeypatch):
    client = TestClient(app)
    assert 'href="/executive"' in client.get("/planning").text
    assert "/static/heat-cells.js" in client.get("/executive").text
    coords = {"lat":16.822570, "lon":100.250233}
    def fake_point(lat, lon, province, **params):
        assert province == "Phitsanulok"
        assert params["method"] == "legacy"
        return dict(eligibility_status="eligible", net_sessions_per_day=16.2, top_pois=[],
                    gross_area_demand_sessions=42.6, competitor_penalty_sessions=26.4)
    monkeypatch.setattr(executive.spatial, "analyze_click_location", fake_point)
    monkeypatch.setattr(executive.spatial, "load_competitors_for_province", lambda *a, **kw: [
        {"name":"A", "lat":16.8225, "lon":100.25, "network":"B"}])
    a = client.post("/api/executive/analyze",json=coords).json()
    assert a["net"] == 16.2 and a["stations"][0]["kw"] is None
    stream = BytesIO()
    Image.new("RGB",(600,380),"#ffd166").save(stream,"PNG")
    req = dict(**coords, site="ทดสอบ", plan=dict(demand=35,kw=120,cabinets=3),
               heatmap=dict(png_base64=b64encode(stream.getvalue()).decode(), year=datetime.now(executive.BANGKOK).year,
                            layer="demand",resolution_km=.5))
    resp = client.post("/api/executive/report.docx",json=req)
    assert resp.status_code == 200
    doc = Document(BytesIO(resp.content))
    text = "\n".join(p.text for p in doc.paragraphs)
    for label in ["ทดสอบ","16.2 ครั้งต่อวัน","35 คันต่อวัน","120 kW × 3 ตู้","6 ช่องจอด","บทสรุปสำหรับผู้บริหาร"]:
        assert label in text
    assert len(doc.inline_shapes) == 2
    assert len(doc.sections[0].header._element.xpath(".//w:drawing")) == 1
    assert "Legacy" not in text and "R7F2" not in text
    assert "เลขที่" not in doc.sections[0].header.paragraphs[0].text
    assert "ผู้ประสานงาน" not in text
    assert sum(bool(p.paragraph_format.page_break_before) for p in doc.paragraphs) == 3
    assert len(doc.tables[-1].rows) == 12
    preview = client.post("/api/executive/preview",json=req["plan"]).json()
    assert "ตู้ดับเพลิง 2 ตู้" in text and "หม้อแปลงบนคานเสาคู่" not in text
    assert "kVA" not in text and "ภาพแนวคิด" not in text
    holder, = doc.element.xpath('.//w:sdt[w:sdtPr/w:tag[@w:val="station_photo"]]')
    assert holder.xpath('./w:sdtPr/w:picture', namespaces=holder.nsmap)
    assert holder.xpath('./w:sdtPr/w:showingPlcHdr', namespaces=holder.nsmap)
    assert holder.xpath('./w:sdtContent/w:p/w:r/w:drawing', namespaces=holder.nsmap)
    rid, = doc.element.xpath('.//w:sdt//a:blip/@r:embed')
    with Image.open(BytesIO(doc.part.related_parts[rid].blob)) as image:
        assert image.getpixel((image.width//2, image.height//2)) == (255, 255, 255)
    assert doc.tables[-1].rows[-1].cells[3].text == f'{preview["totals"][3]:,}'
    req["plan"].update(mount="pair", transformer_kva=630)
    req.update(customer="ลูกค้าทดสอบ", quotation="QT-001", contact="ฝ่ายพัฒนาธุรกิจ")
    personalized = Document(BytesIO(client.post("/api/executive/report.docx", json=req).content))
    assert "QT-001" in personalized.sections[0].header.paragraphs[0].text
    content = " ".join(p.text for p in personalized.paragraphs)
    assert "ลูกค้าทดสอบ" in content and "ฝ่ายพัฒนาธุรกิจ" in content
    assert "18.8 ครั้งต่อวัน" in content
    assert "หม้อแปลงบนคานเสาคู่ ขนาด 630 kVA" in content
    for row, values in zip(personalized.tables[-1].rows[1:], [*preview["rows"], preview["totals"]]):
        assert [c.text for c in row.cells] == [f"{v:,}" if isinstance(v, int) else v for v in values]
    assert client.post("/api/executive/report.docx",json={**req, "contact":"bad\x00"}).status_code == 422
    req["resolution_km"] = .25
    assert client.post("/api/executive/report.docx", json=req).status_code == 422
    req["heatmap"]["resolution_km"] = .25
    fine = Document(BytesIO(client.post("/api/executive/report.docx", json=req).content))
    assert any("250 เมตร" in p.text for p in fine.paragraphs)
    req["heatmap"]["png_base64"] = "invalid"
    assert client.post("/api/executive/report.docx",json=req).status_code == 422


def test_executive_phayao_excludes_water_and_checks_grid():
    client = TestClient(app)
    data = dict(lat=19.1637, lon=99.8834, province="Phayao")
    resp = client.post("/api/executive/analyze", json={**data, "resolution_km": .25})
    assert resp.status_code == 422 and "กว๊านพะเยา" in resp.json()["detail"]
    assert client.post("/api/executive/analyze", json={**data, "resolution_km": .2}).status_code == 422
