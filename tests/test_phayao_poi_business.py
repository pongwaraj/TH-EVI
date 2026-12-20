import csv
import io
from collections import Counter

import pytest
from fastapi.testclient import TestClient

from th_evi import reference_export, spatial
from th_evi.api import app
from th_evi.phayao_water import on_water
from th_evi.poi_groups import business_group


@pytest.mark.parametrize("name, category, expected", [
    ("Tops Plaza Phayao", "lifestyle", "mall"),
    ("ท็อปส์ พลาซ่า พะเยา", "recreation", "mall"),
    ("Tops Robinson", "supermarket", "mall"),
    ("โรบินสัน ไลฟ์สไตล์", "lifestyle", "mall"),
    ("Robinson Lifestyle", "lifestyle", "mall"),
    ("Tops Market", "supermarket", "supermarket"),
    ("Cafe at Robinson Lifestyle", "cafe", "cafe"),
    ("Kwan Phayao lakefront", "recreation", "leisure"),
    ("University of Phayao", "education", "university"),
    ("โรงเรียนเชียงม่วนวิทยาคม", "education", "school"),
])
def test_business_type(name, category, expected):
    assert business_group(dict(name=name, category=category)) == expected


def test_phayao_business_inventory(monkeypatch):
    monkeypatch.setattr(reference_export, "search_openmap", lambda *args: ([
        dict(name="Tops Plaza", lat=19.18658, lon=99.89359, category="mall",
             poi_id="OSM-vector-10306058522", is_charger=False),
    ], "ok"))
    client = TestClient(app)
    points = client.get("/api/pois", params={"province": "พะเยา"}).json()["pois"]
    assert len(points) == len({r["poi_id"] for r in points})
    added = [r for r in points if r["poi_id"].startswith(("phayao_osm_", "phayao_stay_"))]
    assert len(added) >= 840
    assert {r["district"] for r in added} == {
        "เมืองพะเยา", "แม่ใจ", "ดอกคำใต้", "จุน", "ภูกามยาว", "เชียงคำ", "เชียงม่วน", "ปง", "ภูซาง"}
    assert all(not on_water(r) and r["source_url"].startswith(("https://www.openstreetmap.org/", "https://maps.app.goo.gl/")) for r in added)
    assert not any(r["poi_id"].startswith(("phayao_osm_", "phayao_stay_")) for r in spatial.load_pois_for_province("Phayao"))
    params = dict(province="Phayao", south=18.75, north=19.8, west=99.65, east=100.85)
    assert client.get("/api/pois/nearby", params=params).json()["pois"] == []
    assert {"Tops Plaza Phayao", "NE Mall", "ห้างเจริญภัณฑ์ดีพาร์ทเม้นสโตร์"} <= {
        r["name"] for r in points if r["business_group"] == "mall"}
    for group in ("mall", "leisure"):
        response = client.get("/api/reference-export.csv", params={**params, "poi_groups": group})
        rows = csv.DictReader(io.StringIO(response.content.decode("utf-8-sig")))
        ids = Counter(r["รหัสข้อมูล"] for r in rows if r["ประเภทข้อมูล"] == "POI")
        assert ids == Counter(r["poi_id"] for r in points if r["business_group"] == group)
        assert ids["tops_plaza_phayao"] == int(group == "mall")
