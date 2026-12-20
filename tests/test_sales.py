import hashlib
from fastapi.testclient import TestClient
from th_evi import api, db, sales


def test_sales_flow(tmp_path, monkeypatch):
    factory = db.create_session_factory("sqlite:///" + (tmp_path / "sales.db").as_posix())
    monkeypatch.setattr(db, "SessionLocal", factory)
    key = 'test-only-'*4
    with factory.begin() as s:
        s.add(sales.SalesAccess(role="team",digest=hashlib.sha256(key.encode()).hexdigest()))
    c=TestClient(api.app)
    url="/api/sales"
    assert c.get(url+"?province=Phayao").status_code==401
    c.headers["Authorization"]="Bearer "+key
    d=dict(province="Phayao",name="Cafe",owner="A",stage="ใหม่",lat=19.1,lon=99.2,poi_id="xx")
    r=c.post(url,json=d)
    assert r.status_code==200
    assert c.post(url,json=dict(d,poi_id="other")).status_code==409
    assert c.post(url,json=dict(d,lon=99.23)).status_code==409
    patch=url+"/"+str(r.json()["id"])
    update=dict(d,owner="B",stage="สนใจ",version=1,follow="2027-01-10")
    assert c.patch(patch,json=update).status_code==200
    assert c.patch(patch,json=update).status_code==409
    rows=c.get(url+"?province=Phayao").json()
    assert len(rows)==1 and rows[0]["owner"]=="B" and len(rows[0]["history"])==2
    assert c.get(url+"?province=Other").json()==[]


def test_sales_is_display_only():
    for p in ('Chiang Mai','Chiang Rai'):
        original = api.list_map_pois(p)['poi_count']
        assert api.list_map_pois(p,True)['poi_count']>original+1000
        assert api.list_map_pois(p)['poi_count']==original
        assert api.list_chargers(p,True)['station_count']>api.list_chargers(p)['station_count']
