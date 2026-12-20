import csv
import io
from fastapi.testclient import TestClient
from th_evi.api import app
from th_evi import spatial, reference_export

def test_export_filters_area_and_preserves_fields(monkeypatch):
    monkeypatch.setattr(reference_export,'search_openmap',lambda *args:([], 'ok'))
    monkeypatch.setattr(spatial,'load_pois_for_province',lambda p:[{'poi_id':'p1','name':'=สูตร','lat':18.8,'lon':99.,'category':'market','address':'ถนนหนึ่ง','source_url':'https://example.org/p1'}, {'poi_id':'p2','lat':18.9,'lon':99.2}])
    monkeypatch.setattr(spatial,'load_competitors_for_province',lambda p:[{'station_id':'s1','name':'สถานี','lat':18.81,'lon':99.01,'connector_summary':'2 CCS2 DC','guns':2,'ccs2':2,'max_kw':120,'source_url':'https://example.org/s1'}])
    r=TestClient(app).get('/api/reference-export.csv',params=dict(province='Chiang Mai',south=18.79,north=18.82,west=98.99,east=99.02))
    assert r.status_code==200 and r.content.startswith(b'\xef\xbb\xbf')
    assert r.headers['X-POI-Count']=='1' and r.headers['X-Station-Count']=='1' and r.headers['X-OpenMap-Status']=='ok'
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


def test_public_map_adds_and_deduplicates(monkeypatch):
    monkeypatch.setattr(spatial, 'load_pois_for_province', lambda p: [{'poi_id':'seed','name':'ร้านหนึ่ง','lat':13.28,'lon':100.92}])
    monkeypatch.setattr(spatial, 'load_competitors_for_province', lambda p: [])
    monkeypatch.setattr(reference_export,'search_openmap',lambda *a: ([
        {'name':'ร้านหนึ่ง','lat':13.28,'lon':100.92,'is_charger':False,'category':'shop'},
        {'name':'สถานีอ้างอิง','lat':13.281,'lon':100.921,'is_charger':True,'category':'charging_station','verification_status':'OSM map context - unverified'}], 'ok'))
    r=TestClient(app).get('/api/reference-export.csv',params=dict(province='Chon Buri',south=13.27,north=13.29,west=100.91,east=100.94))
    rows=list(csv.DictReader(io.StringIO(r.content.decode('utf-8-sig'))))
    assert r.headers['X-POI-Count']=='1' and r.headers['X-Station-Count']=='1' and len(rows)==2
    assert rows[1]['กำลังสูงสุด kW']=='' and 'unverified' in rows[1]['สถานะตรวจสอบ']


def test_database_unavailable_is_not_reported_as_empty(monkeypatch):
    monkeypatch.setenv('DATABASE_URL','postgresql://not-available')
    monkeypatch.setattr(reference_export,'get_session_factory',lambda: (_ for _ in ()).throw(RuntimeError('db down')))
    response=TestClient(app).get('/api/reference-export.csv',params=dict(province='Chon Buri',south=13.27,north=13.29,west=100.91,east=100.94))
    assert response.status_code==503

def test_openmap_limits_area_and_reports_errors(monkeypatch):
    from th_evi import openmap_reference as osm
    rows,status=osm.search(5,21,97,106)
    assert not rows and status=='too_large'
    monkeypatch.setattr(osm,'_get',lambda *args: (_ for _ in ()).throw(TimeoutError()))
    rows,status=osm.search(13.28,13.29,100.92,100.93)
    assert not rows and status=='unavailable'

def test_business_groups_filter_map_and_csv(monkeypatch):
    rows = [dict(name=tag, category=tag, lat=18.8, lon=99) for tag in
            ['restaurant','cafe','convenience','community_mall','university','school','hotel','restaurant_cafe','unknown']]
    rows[1]['phone'] = '0812345678'
    monkeypatch.setattr(spatial,'load_pois_for_province', lambda p: rows)
    monkeypatch.setattr(spatial,'load_competitors_for_province', lambda p: [dict(name='DC',lat=18.8,lon=99)])
    monkeypatch.setattr(reference_export,'search_openmap',lambda *args: ([
        dict(name='Coffee',category='cafe',lat=18.8,lon=99,is_charger=False,_public=True),
        dict(name='Inn',category='hotel',lat=18.8,lon=99,is_charger=False,_public=True)],'ok'))
    client = TestClient(app)
    assert [p['business_group'] for p in client.get('/api/pois').json()['pois']] == [
        'restaurant','cafe','grocery','mall','university','school','hotel','food','other']
    def export(groups):
        return client.get('/api/reference-export.csv',params=dict(province='Chiang Mai',south=18,north=19,west=98,east=100,poi_groups=groups))
    response = export('cafe')
    result = list(csv.DictReader(io.StringIO(response.content.decode('utf-8-sig'))))
    assert [r['ชื่อสถานที่'] for r in result] == ['cafe','Coffee','DC']
    assert result[0]['โทรศัพท์'] == '0812345678'
    assert response.headers['X-OpenMap-Count'] == '1'
    assert export('').headers['X-POI-Count'] == '0'
    assert export('invalid').status_code == 422


def test_sales_map_nearby_and_csv_keep_the_same_inventory(monkeypatch):
    from th_evi import sales_catalog

    area = dict(province="Chiang Mai", south=18, north=19, west=98, east=100)
    base = dict(name="Anchor", lat=18.7, lon=99, category="hotel")
    extra = dict(base, name="Hotel North", lat=18.8, province="Chiang Mai",
                 kind="poi", ref="north1", phone="+6653000000")
    monkeypatch.setattr(spatial, "load_pois_for_province", lambda p: [base, dict(base, name="Second")])
    monkeypatch.setattr(spatial, "load_competitors_for_province", lambda p: [])
    monkeypatch.setattr(sales_catalog, "catalog", lambda: ([extra], []))
    monkeypatch.setattr(reference_export, "search_openmap", lambda *args: ([dict(extra, poi_id="osm1", is_charger=False)], "ok"))
    client = TestClient(app)
    for sales in (False, True):
        points = client.get("/api/pois", params=dict(province="Chiang Mai", sales=sales)).json()["pois"]
        params = dict(area, sales=sales)
        nearby = client.get("/api/pois/nearby", params=params).json()["pois"]
        assert len(points) == 2 + int(sales)
        assert len(nearby) == int(not sales)
        result = client.get("/api/reference-export.csv", params=params)
        assert result.status_code == 200
        csv_text = result.content.decode("utf-8-sig")
        assert len(list(csv.reader(io.StringIO(csv_text)))) == 4
        for point in points + nearby:
            assert csv_text.count(point["name"]) == 1
        assert "poi_id" not in base
