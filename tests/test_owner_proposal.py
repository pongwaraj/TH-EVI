from base64 import b64encode
from io import BytesIO

from docx import Document
from fastapi.testclient import TestClient
from PIL import Image

from th_evi.api import app


ONE_NIMMAN = {
    "site_name": "One Nimman", "province": "เชียงใหม่", "lat": 18.800458, "lon": 98.969746,
    "bays": 10, "total_kw": 720, "term_years": 15, "rent_per_bay_month": 3500,
    "rent_increase_pct": 10, "rent_interval_years": 3, "gp_per_kwh": "0.80",
    "first_year_sessions_per_day": 80, "growth_pct": 10, "kwh_per_session": 27,
    "days_per_year": 365,
}


def test_one_nimman_preview_and_word_match_reference():
    client = TestClient(app)
    preview = client.post("/api/owner-proposals/preview", json=ONE_NIMMAN)
    assert preview.status_code == 200, preview.text
    result = preview.json()
    assert result["total_rent"] == "7692426.00"
    assert result["total_gp"] == "20039539.65"
    assert result["difference"] == "12347113.65"
    annual_rent_by_period = ["420000.00", "462000.00", "508200.00", "559020.00", "614922.00"]
    assert [r["annual_rent"] for r in result["rows"]] == [rent for rent in annual_rent_by_period for _ in range(3)]
    assert result["rows"][0]["annual_gp"] == "630720.00"
    assert result["rows"][-1]["annual_gp"] == "2395158.15"

    image = BytesIO()
    Image.new("RGB", (400, 250), "#ef476f").save(image, format="PNG")
    snapshot = {"png_base64": b64encode(image.getvalue()).decode(), "layer": "demand",
                "resolution_km": 0.5, "year": 2026}
    word = client.post("/api/owner-proposals/download.docx", json={**ONE_NIMMAN, "heatmap": snapshot})
    assert word.status_code == 200
    assert word.headers["content-disposition"].startswith("attachment;")
    doc = Document(BytesIO(word.content))
    assert len(doc.inline_shapes) == 1
    assert any("TH-EVI Planning" in p.text and "Demand" in p.text for p in doc.paragraphs)
    rows = doc.tables[-1].rows
    assert len(rows) == 17
    for expected, actual in zip(result["rows"], list(rows)[1:-1]):
        assert actual.cells[3].text.replace(",", "") == expected["annual_gp"]
        assert actual.cells[4].text.replace(",", "") == expected["annual_rent"]
    assert [c.text for c in rows[-1].cells][-2:] == ["20,039,539.65", "7,692,426.00"]


def test_proposal_requires_explicit_demand_and_valid_rent_interval():
    input_data = {**ONE_NIMMAN, "rent_interval_years": 0}
    del input_data["first_year_sessions_per_day"]
    response = TestClient(app).post("/api/owner-proposals/preview", json=input_data)
    assert response.status_code == 422
    assert {x["loc"][-1] for x in response.json()["detail"]} == {
        "rent_interval_years", "first_year_sessions_per_day",
    }
