import csv
import io
from fastapi.testclient import TestClient
from th_evi.api import app
from th_evi import spatial

def test_export_filters_area_and_preserves_fields(monkeypatch):
    monkeypatch.setattr(spatial,'load_pois_for_province',lambda p:[{'poi_id':'p1','name':'=สูตร','lat':18.8,'lon':99.,'category':'market','address':'ถนนหนึ่ง','source_url':'https://example.org/p1'}, {'poi_id':'p2','lat':18.9,'lon':99.2}])
    monkeypatch.setattr(spatial,'load_competitors_for_province',lambda p:[{'station_id':'s1','name':'สถานี','lat':18.81,'lon':99.01,'connector_summary':'2 CCS2 DC','guns':2,'ccs2':2,'max_kw':120,'source_url':'https://example.org/s1'}])
    r=TestClient(app).get('/api/reference-export.csv',params=dict(province='Chiang Mai',south=18.79,north=18.82,west=98.99,east=99.02))
    assert r.status_code==200 and r.content.startswith(b'\xef\xbb\xbf')
    rows=list(csv.DictReader(io.StringIO(r.content.decode('utf-8-sig'))))
    assert len(rows)==2
    assert rows[0]['ชื่อสถานที่']=="'=สูตร" and rows[0]['ที่อยู่']=='ถนนหนึ่ง'
    assert rows[1]['จำนวนหัวทั้งหมด']=='2.0' and rows[1]['หัว CCS2']=='2'
    assert rows[1]['กำลังสูงสุด kW']=='120.0' and rows[1]['แหล่งข้อมูล']=='https://example.org/s1'
    assert '18.810000%2C99.010000' in rows[1]['ลิงก์ Google Maps']

def test_reject_invalid_selection():
    c=TestClient(app)
    assert c.get('/api/reference-export.csv',params=dict(province='Chiang Mai',south=19,north=18,west=98,east=99)).status_code==422
    assert c.get('/api/reference-export.csv',params=dict(province='invalid',south=18,north=19,west=98,east=99)).status_code==422
