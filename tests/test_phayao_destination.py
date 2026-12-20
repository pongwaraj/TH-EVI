import csv
import io
from collections import Counter

import pytest
from fastapi.testclient import TestClient
from shapely.geometry import Polygon

from th_evi.api import app
from th_evi.phayao_water import lake
from th_evi.phayao_destination import destination_surface
from th_evi.reference_export import map_pois, split_public

client = TestClient(app)


def test_leads_match_pois_and_live_aliases():
    rows = map_pois("Phayao")
    response = client.get("/api/phayao/hotel-leads.csv")
    leads = list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig"))))
    pois = client.get("/api/pois", params={"province": "พะเยา"}).json()["pois"]
    hotels = [r for r in pois if r["business_group"] == "hotel"]
    assert Counter(r["รหัส POI"] for r in leads) == Counter(r["poi_id"] for r in hotels)
    assert len(hotels) >= 64
    assert sum("Hop Inn" in r["name"] for r in hotels) == 1
    assert not any("UP Dorm" in r["name"] for r in hotels)
    assert all(r["แนวทางติดตาม"] and r["Google Maps"] for r in leads)
    assert any("ABIZZ" in r["ชื่อที่พัก"] and r["ข้อมูลจุดชาร์จเดิม"] for r in leads)
    assert any("Waterside" in r["ชื่อที่พัก"].title() and "นอกพื้นที่" in r["ที่จอดรถ"] for r in leads)
    for key in ("130383126391","54050118301"):
        assert split_public([{"poi_id":"OSM-vector-"+key}],rows,[]) == ([],[])


@pytest.mark.parametrize("size",[.25,.5,1])
def test_stay_grid(size):
    data = client.get("/api/heatmap/phayao-destination",params={"resolution_km":size}).json()
    assert data["forecast_available"] is False
    points = data["points"]
    assert max(p["intensity"] for p in points) == 1
    ids = [i for p in points for i in p["ids"]]
    assert len(set(ids)) == len(ids) >= 63
    assert sum(p["hotels"] for p in points) == len(ids)
    assert len(ids) == len([r for r in map_pois("Phayao") if r.get("shore_m") is not None and not r.get("hold")])
    for p in points:
        assert p["room_hours"] == p["known_rooms"]*8
        (y,x),(v,u) = p["bounds"]
        rings = p["land_polygons"] or [[[[y,x],[y,u],[v,u],[v,x]]]]
        for part in rings:
            coords = [[(lon,lat) for lat,lon in ring] for ring in part]
            assert Polygon(coords[0],coords[1:]).intersection(lake()).area < 1e-12


def test_stay_inputs_and_unknowns():
    for bad in ({"resolution_km":0},{"hours":25}):
        assert client.get("/api/heatmap/phayao-destination",params=bad).status_code == 422
    row = dict(lat=19.17,lon=99.91,category="hotel",poi_id="A")
    points = destination_surface([row,dict(row,category="cafe"),dict(row,rooms=140,poi_id="B")],.5,8)["points"]
    assert len(points) == 1
    assert points[0]["sites_with_rooms"] == 1 and points[0]["score"] == 3
    assert points[0]["room_hours"] == 1120
    longer = destination_surface([row,dict(row,rooms=140,poi_id="B")],.5,12)["points"][0]
    assert longer["score"] == 3.5 and longer["room_hours"] == 1680
