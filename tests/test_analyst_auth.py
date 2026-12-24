import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, insert

from th_evi import analyst_auth as auth
from th_evi.api import app

BASE = "/api/analyst/"
REPORTS = ["/api/area-analysis.pdf", "/api/owner-analysis.pdf", "/api/analysis-pair.zip"]
PASSWORD = "only-for-isolated-tests"


@pytest.fixture
def client(tmp_path, monkeypatch):
    engine = create_engine("sqlite:///" + (tmp_path / "test.sqlite").as_posix())
    monkeypatch.setattr(auth, "engine", lambda: engine)
    auth.schema.create_all(engine)
    with engine.begin() as db:
        db.execute(insert(auth.users).values(username="manager", role="admin", active=True,
            password_hash=auth.hash_password(auth.SecretStr(PASSWORD))))
    with TestClient(app, base_url="https://testserver") as c:
        yield c
    engine.dispose()


def login(client, name):
    return client.post(BASE+"login", json={"username":name, "password":PASSWORD})


def test_access(client):
    assert 'id="login"' in client.get("/analyst").text
    assert client.get("/static/analyst.html").status_code == 404
    assert client.get(BASE+"provinces").status_code == 401
    for url in REPORTS:
        assert client.post(url,json={}).status_code == 401
    res = login(client,"manager")
    assert res.status_code == 200
    assert "HttpOnly" in res.headers["set-cookie"] and "Secure" in res.headers["set-cookie"]
    page = client.get("/analyst")
    assert 'id="map"' in page.text
    assert page.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    for script in ("analyst.js", "area-report.js"):
        source = client.get("/static/" + script).text
        assert "https://tile.openstreetmap.org/{z}/{x}/{y}.png" in source
        assert "referrerPolicy:'strict-origin'" in source
    assert client.put(BASE+"staff/manager",json={"role":"viewer","active":False}).status_code == 403
    assert client.post(BASE+"staff",json={"username":"testuser","password":PASSWORD,"role":"viewer"}).is_success
    assert "password" not in client.get(BASE+"staff").text
    with TestClient(app, base_url="https://testserver") as other:
        assert login(other,"testuser").is_success
        assert other.get(BASE+"staff").status_code == 403
        assert other.get(BASE+"provinces").is_success
        for url in REPORTS:
            assert other.post(url,json={}).status_code == 403
        assert client.put(BASE+"staff/testuser",json={"role":"analyst","active":True}).is_success
        assert other.get(BASE+"me").status_code == 401
        assert login(other,"testuser").is_success
        for url in REPORTS:
            assert other.post(url,json={}).status_code == 422
        assert client.put(BASE+"staff/testuser",json={"role":"analyst","active":False}).is_success
        assert other.get(BASE+"me").status_code == 401
        assert login(other,"testuser").status_code == 401
    assert client.post(BASE+"logout",json={}).is_success
    assert client.get(BASE+"me").status_code == 401


def test_limits(client):
    invalid = client.post(BASE+"login", json={"username":"manager", "password":"shortpwd"})
    assert invalid.status_code == 422 and "shortpwd" not in invalid.text
    assert client.post(BASE+"login",headers={"sec-fetch-site":"cross-site"},
        json={"username":"manager","password":PASSWORD}).status_code == 403
    for _ in range(6):
        assert login(client,"unknown").status_code == 401
    assert login(client,"unknown").status_code == 429

def test_personal_history_and_pagination(client):
    from types import SimpleNamespace
    from th_evi.analyst_data import record
    assert client.get(BASE+"history").status_code == 401
    login(client,"manager")
    pin = SimpleNamespace(site="Meta Mall",province="Chiang Mai",lat=18.82,lon=99.04,year=2026,heatmap=None)
    for role in ("viewer","analyst"):
        assert client.post(BASE+"staff",json={"username":role,"password":PASSWORD,"role":role}).is_success
    record(SimpleNamespace(username="manager"),pin,"area")
    for _ in range(26):
        record(SimpleNamespace(username="analyst"),pin,"pair")
    page = client.get(BASE+"history").json()
    assert len(page["items"]) == 25 and page["more"]
    assert len(client.get(BASE+"history?before="+str(page["items"][-1]["id"])).json()["items"])==2
    login(client,"viewer")
    assert client.get(BASE+"history").status_code==403
    login(client,"analyst")
    assert client.post(REPORTS[0],json={}).status_code==422
    page = client.get(BASE+"history?username=manager").json()
    assert all(row["username"]=="analyst" for row in page["items"])
    assert len(client.get(BASE+"history?before="+str(page["items"][-1]["id"])).json()["items"])==1
