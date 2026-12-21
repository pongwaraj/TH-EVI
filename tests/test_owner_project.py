from decimal import Decimal
from types import SimpleNamespace

import pytest
from th_evi.owner_project import Plan, projection, content, picture


def project(**changes):
    inputs = dict(name="สหกรณ์", address="พะเยา", location="ถนนพหลโยธิน",
                  rationale="เปิดให้บุคคลทั่วไป", kw=120, cabinets=2, bays=4,
                  investment=3800000, cars=30, growth=15, energy=35, price=7.9,
                  cost=4, fee=5, upkeep=36000, rent=0, days=365, hours=24,
                  minutes=45, photo="", heatmap="", layer="net")
    return Plan(**{**inputs, **changes})


point = SimpleNamespace(lat=19.1669363, lon=99.9106083, year=2026, resolution_km=1)


def test_coop_reference():
    rows, months = projection(project())
    assert rows[0][2:4] == (3027675, Decimal("1307291.25"))
    assert round(months, 1) == Decimal("30.8")
    assert round(rows[-1][-1]) == 23113807
    report = content(project(), point, 52.7)
    assert "56.9%" in report["first"][2][0]
    assert "2 ปี 7 เดือน" in report["payoff"]
    assert report["paid"] == 3


def test_changed_inputs_and_no_payback():
    rows, months = projection(project(fee=10, rent=10000, growth=0))
    assert rows[0][3] == rows[-1][3] == Decimal("1145907.50")
    assert months > 36
    data = content(project(cost=9), point, None)
    assert data["paid"] is None
    assert "ยังไม่คืนทุน" in data["payoff"]
    assert "คัดกรอง" in data["first"][2][0]


def test_invalid_plan():
    with pytest.raises(ValueError):
        content(project(hours=3), point, 0)
    with pytest.raises(ValueError):
        picture("bad-image", (10,10))
    with pytest.raises(ValueError):
        project(fee=101)


def test_owner_preview_matches_export_calculation(monkeypatch):
    from fastapi.testclient import TestClient
    from th_evi import api

    monkeypatch.setattr(api, "click_analysis", lambda _: {"net_sessions_per_day": 52.7})
    client = TestClient(api.app)
    payload = {"point": vars(point) | {"province": "Phayao"}, "plan": project().model_dump(mode="json")}
    result = client.post("/api/owner-project/preview", json=payload)
    assert result.status_code == 200
    data = result.json()
    assert (data["net"], data["share"], data["cash"], data["revenue"]) == (52.7, 56.9, "1,307,291", "3,027,675")
    assert "2 ปี 7 เดือน" in data["payoff"]
    payload["plan"]["cars"] = "3.27"
    assert "ยังไม่คืนทุน" in client.post("/api/owner-project/preview", json=payload).json()["payoff"]
    payload["plan"]["hours"] = 0
    assert client.post("/api/owner-project/preview", json=payload).status_code == 422


def test_package_reference_exposes_only_customer_prices():
    from th_evi.api import owner_packages

    packages = owner_packages()
    assert all(set(p) == {"code", "kw", "bays", "investment"} for p in packages)
    assert any(p["code"] == "INT-M-4-120" and p["bays"] == 4 for p in packages)
