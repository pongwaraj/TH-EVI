import pytest
from fastapi.testclient import TestClient
from th_evi import api, spatial
from th_evi.demand_segments import preview, allocate


@pytest.mark.parametrize("province,lat,lon,old,new,groups", [
    ("Phayao",19.138918,99.911340,14.4,14.4,[7.2,5.76,1.44]),
    ("Lampang",17.650371,99.248910,5.2,.98,[.1,.05,.83]),
    ("Chiang Rai",19.095801,99.439748,1.4,1.54,[.15,.62,.77]),
    ("Chiang Rai",19.114725,99.462435,1.4,1.54,[.08,.46,1.0]),
])
def test_base_case(monkeypatch, province, lat, lon, old, new, groups):
    monkeypatch.setattr(spatial, "_post_json", lambda *a, **kw: {"elements": []})
    payload = dict(province=province, lat=lat, lon=lon, year=2026)
    response = TestClient(api.app).post("/api/demand-segments", json=payload)
    assert response.status_code == 200
    r = response.json()
    assert (r["before"], r["after"]) == (old, new)
    assert [r[k] for k in ("local","destination","through")] == groups
    assert sum(groups) == pytest.approx(new)
    base = api.click_analysis(api.ClickAnalysisRequest(**payload))
    assert base["gross_area_demand_sessions"] == old
    assert preview(dict(base, eligibility_status="rejected")) is None
    assert preview(dict(base, top_pois=[])) is None
    if province != "Phayao":
        assert preview(base, capture=0)["after"] == 0
        print(province, [preview(base,capture=c)["after"] for c in (.1,.2,.35)])


def test_invalid_mix():
    with pytest.raises(ValueError):
        allocate(1, (20,50,40))
