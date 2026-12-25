from decimal import Decimal as D
import pytest

from th_evi.analyst_investment import investment, whole
from th_evi.analyst_word import WordPin
from th_evi.area_returns import compare


def project(**kwargs):
    pin = WordPin(province="Phitsanulok", lat=16.823044, lon=100.250026,
                  **dict(dict(visits=35, session_kwh=30, invest_growth=15, invest_kw=180,
                              invest_units=2, invest_ports=2, invest_capex=4600000), **kwargs))
    return investment(pin, compare(pin))


def test_anan_180():
    result = project()
    assert result["months"] == 29
    assert [whole(result[k]) for k in ("target_kwh", "target_sales", "target_gross")] == [7781400,61473060,35055207]
    assert len(result["rows"]) == 10
    assert result["limited"] == 8
    assert result["rows"][-1]["served"] == 88
    assert whole(result["rows"][0]["gross"]) == 1726541
    assert result["totals"]["revenue"] < result["target_sales"]
    assert result["rows"][-1]["balance"] == result["totals"]["cash"] - 4600000


def test_anan_30():
    result = project(visits=20, invest_growth=10, invest_kw=30, invest_units=4,
                     invest_ports=1, invest_capex=2250000)
    assert result["limited"] is None
    assert result["months"] == 26
    assert [whole(result["totals"][k]) for k in ("energy", "revenue", "gross")] == [3490296,27573338,15723783]


def test_costs_and_scenarios():
    a = project(invest_case="best", visits_best=40, invest_land="rent", rent=3500, annual_cost=12000)
    b = project(invest_case="low", visits_low=10, invest_land="share", rate="0.8")
    assert a["first"] == 40 and b["first"] == 10
    assert a["totals"]["land"] == 3500 * 4 * 120
    assert a["totals"]["gross"] - a["totals"]["cash"] == a["totals"]["land"] + 120000
    assert b["totals"]["land"] == D("0.8") * b["totals"]["energy"]
    assert project(visits=0)["months"] is None
    assert project(energy_cost=10)["months"] is None
    for missing in ("visits","invest_capex","invest_kw"):
        with pytest.raises(ValueError):
            project(**{missing: None})


def test_investment_word_without_heatmap(monkeypatch):
    from base64 import b64encode
    from io import BytesIO
    from docx import Document
    from PIL import Image
    from th_evi import analyst_word as word

    buf = BytesIO()
    Image.new("RGB", (626, 626), "gray").save(buf, "PNG")
    monkeypatch.setattr(word.spatial, "load_pois_for_province", lambda *args: [])
    monkeypatch.setattr(word.spatial, "load_competitors_for_province", lambda *args: [])
    pin = WordPin(province="Bangkok", lat=13.7563, lon=100.5018, visits=20,
                  session_kwh=30, invest_capex=2250000, invest_growth=10, invest_kw=30,
                  invest_units=4, invest_ports=1, location_only=True,
                  competition_map=b64encode(buf.getvalue()).decode())
    doc = Document(BytesIO(word.build(pin, owner=False, investor=True)))
    assert len(doc.inline_shapes) == 2
    assert len(doc.tables[-1].rows) == 12
    assert doc.tables[-1].rows[-1].cells[3].text == "27,573,338"
    assert "เดือนที่ 26" in doc.element.xml
    assert "ยังไม่มีข้อมูล Heat Map" in doc.element.xml
