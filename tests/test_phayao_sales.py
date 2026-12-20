import csv
import io
import re
from collections import Counter

from fastapi.testclient import TestClient

from th_evi.api import app
from th_evi.phayao_sales import prioritize
from th_evi import spatial

client = TestClient(app)


def test_phayao_rankings_and_evidence():
    data = client.get("/api/pois", params={"province": "Phayao"}).json()["pois"]
    rows = {r["poi_id"]:r for r in data if r.get("business_group") == "hotel"}
    reviews = spatial._read_csv(spatial.DATA_DIR / "phayao_hotel_review.csv")
    assert len(reviews) == len(rows) == 64
    assert {r["poi_id"] for r in reviews} == set(rows)
    for row in rows.values():
        assert row["checklist"] and row["ev_status"]
        for field, source in [("phone","contact_source"), ("rooms","room_source"),
                              ("parking","parking_source"), ("parking_spaces","parking_source"),
                              ("ev_report","ev_source"), ("sales_note","note_source")]:
            if row.get(field):
                assert row[source].startswith("https://"), (row["name"],field)
        if row["phone"]:
            assert re.fullmatch(r"(?:02-\d{3}-\d{4}|0\d{2}-\d{3}-\d{3,4})", row["phone"])
        if not row["ev_report"]:
            assert "ยังไม่ทราบ" in row["ev_status"]
    for mode in ("ac", "dc"):
        response = client.get("/api/phayao/hotel-leads.csv", params={"sort":mode})
        assert response.status_code == 200 and response.content.startswith(b"\xef\xbb\xbf")
        leads = list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig"))))
        assert Counter(r["รหัส POI"] for r in leads) == Counter(rows.keys())
        assert [r["ลำดับ "+mode.upper()] for r in leads] == [str(i) for i in range(1,64)]+[""]
        assert leads[-1]["คิว "+mode.upper()] == "พัก"
        assert leads[-1]["ชื่อที่พัก"] == "พะเยารอเธอ"
        for r in leads[:-1]:
            assert r["คิว "+mode.upper()] == rows[r["รหัส POI"]][mode+"_tier"]
            assert r["เหตุผล "+mode.upper()]
    assert client.get("/api/phayao/hotel-leads.csv?sort=other").status_code == 422


def test_sales_tiers_are_separate_and_do_not_infer_equipment():
    def sample(key, **kwargs):
        return dict(poi_id=key, lat=19.17, lon=99.91, shore_m=500, phone="054-111-111", **kwargs)
    a,b,c,d = prioritize([
        sample("hotel",rooms="120",parking="มีที่จอดในพื้นที่"),
        sample("public",rooms="6",parking="ลานสาธารณะ",parking_spaces="6"),
        sample("offsite",rooms="100",parking="ที่จอดนอกพื้นที่",parking_spaces="100"),
        sample("unknown")],{},[])
    assert (a["ac_tier"],a["dc_tier"]) == ("A","C")
    assert (b["ac_tier"],b["dc_tier"]) == ("C","B")
    assert (c["ac_tier"],c["dc_tier"]) == ("C","C")
    assert not d.get("ev_report") and not d.get("dc_near")
