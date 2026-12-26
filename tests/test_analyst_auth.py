import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, insert

from th_evi import analyst_auth as auth
from th_evi.api import app

BASE = "/api/analyst/"
REPORTS = ["/api/area-analysis.pdf", "/api/owner-analysis.pdf", "/api/analysis-pair.zip",
           BASE + "area.docx", BASE + "proposal.docx"]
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

def test_project_access_and_revisions(client):
    url = BASE+"projects"
    payload = dict(site="Meta Mall", province="Chiang Mai", lat=18.822, lon=99.042,
                   stage="survey", metric="net", grid=0.5, visits="11.35", payment="rent",
                   rate="0.2345", rent="2400", notes="ตรวจพื้นที่")
    assert client.get(url).status_code==401
    login(client,"manager")
    for name in ("viewer","alice","bob"):
        assert client.post(BASE+"staff",json={"username":name,"password":PASSWORD,
            "role":"viewer" if name=="viewer" else "analyst"}).is_success
    login(client,"viewer")
    assert client.get(url).status_code==403
    assert client.post(url,json=payload).status_code==403
    login(client,"alice")
    for invalid in ({"site":" "},{"rent":-1},{"stage":"bad"},{"owner":"manager"}):
        assert client.post(url,json={**payload,**invalid}).status_code==422
    row=client.post(url,json=payload).json()
    target=url+"/"+str(row["id"])
    assert row["details"]["rate"]=="0.2345" and row["owner"]=="alice"
    login(client,"bob")
    assert client.get(url).json()==[]
    assert client.get(target+"/timeline").status_code==404
    assert client.put(target,json=payload).status_code==404
    login(client,"manager")
    assert len(client.get(url).json())==1
    payload.update(stage="presented",revision=1)
    assert client.put(target,json=payload).json()["revision"]==2
    assert client.put(target,json=payload).status_code==409
    login(client,"alice")
    assert [e["stage"] for e in client.get(target+"/timeline").json()]==["presented","survey"]

def test_analyst_preview(client, monkeypatch):
    from types import SimpleNamespace
    from th_evi import area_pdf
    def example(pin):
        return SimpleNamespace(proposal=SimpleNamespace(description="DC 120", basis="sample",
                               demand=pin.visits, cases=[("Low", pin.visits_low, []),
                               ("Base", pin.visits, []), ("Best", pin.visits_best, [])]),
                               pois=[], nearby_dc=[], rivals=[(2.9, {}), (3.1, {})])
    monkeypatch.setattr(area_pdf, "Report", example)
    url=BASE+"projects/preview"
    body=dict(province="Chiang Mai",lat=18.822,lon=99.042)
    assert client.post(url,json=body).status_code==401
    login(client,"manager")
    assert client.post(url,json=body).json()==dict(station="DC 120",basis="sample",rivals=1,targets=[],nearby=[],stations=[])
    custom = dict(body, visits_low=11, visits=27, visits_best=35, business="restaurant")
    assert client.post(url,json=custom).json()["targets"] == [11,27,35]
    assert client.post(url,json=dict(custom,visits_low=30)).status_code == 422
    assert client.post(url,json={**body,"rent":-1}).status_code==422
    assert client.get(BASE+"projects").json()==[]
    assert client.get(BASE+"history").json()["items"]==[]


def test_google_budget_defaults_and_limits(client, monkeypatch):
    from th_evi import places_budget as budget
    from sqlalchemy.exc import OperationalError
    endpoint=BASE+"places/reserve"
    monkeypatch.delenv("TH_EVI_PLACES_QUOTA_VERIFIED",raising=False)
    monkeypatch.setenv("TH_EVI_PLACES_BROWSER_KEY","test-only")
    assert client.post(endpoint,json={}).status_code==401
    login(client,"manager")
    assert client.post(endpoint,json={}).json()=={"enabled":False}
    monkeypatch.setenv("TH_EVI_PLACES_QUOTA_VERIFIED","yes")
    monkeypatch.setenv("TH_EVI_PLACES_MONTHLY_LIMIT","2")
    assert client.post(endpoint,json={},headers={"sec-fetch-site":"cross-site"}).status_code==403
    for _ in range(2):
        result=client.post(endpoint,json={})
        assert result.json()["key"]=="test-only" and "no-store" in result.headers["cache-control"]
    assert client.post(endpoint,json={}).json()=={"enabled":False,"reason":"limit"}
    def down(*args):
        raise OperationalError("down",{},Exception())
    monkeypatch.setattr(budget,"reserve",down)
    assert client.post(endpoint,json={}).json()=={"enabled":False,"reason":"unavailable"}


def test_daily_limit_and_rollover(client):
    from th_evi import places_budget as b
    from datetime import datetime,timezone,timedelta
    from sqlalchemy import select
    day=datetime(2026,12,31,tzinfo=timezone.utc)
    with auth.engine().begin() as db:
        db.execute(b.usage.insert(),[dict(period="2026-12-31",reserved=249),dict(period="2026-12",reserved=249)])
    b.reserve(7750,day)
    with pytest.raises(b.Exhausted):
        b.reserve(7750,day)
    b.reserve(7750,day+timedelta(days=1))
    with auth.engine().connect() as db:
        assert dict(db.execute(select(b.usage)).all())=={"2026-12-31":250,"2026-12":250,"2027-01-01":1,"2027-01":1}


def test_activation(client):
    import time
    data=dict(username='temporary',password='testtemp')
    stored=auth.hash_password(auth.SecretStr(data['password']))
    with auth.engine().begin() as db:
        db.execute(insert(auth.users).values(username='temporary',role='analyst',active=True,
            password_hash=stored+':'+str(int(time.time())+600)))
    assert client.post(BASE+'login',json=data).json()=={'change_required':True}
    assert client.get(BASE+'me').status_code==401
    assert client.post(BASE+'login',json=dict(data,replacement=PASSWORD)).is_success
    assert client.get(BASE+'me').json()['role']=='analyst'
    assert client.post(BASE+'login',json=data).status_code==422

def test_cli_creates_every_analyst_table_on_fresh_database(tmp_path):
    import os
    import subprocess
    import sys
    from sqlalchemy import inspect

    url = "sqlite:///" + (tmp_path / "analyst.sqlite").as_posix()
    for _ in range(2):
        subprocess.run([sys.executable, "-m", "th_evi.analyst_auth", "--init-schema"],
                       env=dict(os.environ, TH_EVI_DB_URL=url), check=True)
    engine = create_engine(url)
    try:
        assert set(inspect(engine).get_table_names()) == set(auth.schema.tables)
        with engine.connect() as conn:
            assert conn.execute(auth.users.select()).first() is None
    finally:
        engine.dispose()


def test_original_archive_permissions_and_versions(client):
    from types import SimpleNamespace
    from th_evi.analyst_data import record
    from th_evi.area_pdf import Pin
    from th_evi.area_returns import compare
    login(client,"manager")
    for role in ("viewer","analyst"):
        assert client.post(BASE+"staff",json={"username":role,"password":PASSWORD,"role":role}).is_success
    for kind, visits in [("owner", 11), ("owner", 20), ("pair", 20), ("word", 30)]:
        pin = Pin(site="Test", province="Chiang Mai", lat=18.78, lon=99, visits=visits)
        record(SimpleNamespace(username="analyst"),pin,kind,str(visits).encode(),
               SimpleNamespace(pin=pin,proposal=compare(pin)))
    items=client.get(BASE+"history").json()["items"]
    assert [item["version"] for item in items] == [1,1,2,1]
    assert "content" not in items[-1] and items[-1]["snapshot"]["visits"]=="11"
    url=BASE+"history/"+str(items[-1]["id"])+"/file"
    assert client.get(url).content==b"11"
    assert client.get(BASE+"history/999/file").status_code==404
    login(client,"analyst")
    assert client.get(url).content==b"11"
    assert len(client.get(BASE+"history").json()["items"])==4
    record(SimpleNamespace(username="manager"),pin,"owner",b"private",
           SimpleNamespace(pin=pin,proposal=compare(pin)))
    assert client.get(BASE+"history/"+str(items[0]["id"]+1)+"/file").status_code==404
    login(client,"viewer")
    assert client.get(url).status_code==403
