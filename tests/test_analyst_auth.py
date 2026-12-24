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
    assert 'id="map"' in client.get("/analyst").text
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
