from th_evi.heatmap import generate_province_heatmap
from th_evi.spatial import load_pois_for_province, load_competitors_for_province, km_between, is_analysis_only_target_poi
from th_evi.competition import competitor_evidence

def test_bangsaen_preparation():
    target=(13.285898,100.928058)
    pois=load_pois_for_province('Chon Buri')
    pin=next(p for p in pois if p['poi_id']=='bangsaen_dcondo_analysis')
    assert is_analysis_only_target_poi(pin)
    stations=load_competitors_for_province('Chon Buri',False)
    close=[r for r in stations if km_between(*target,float(r['lat']),float(r['lon']))<.1]
    assert len(close)==1
    evidence=competitor_evidence(close[0])
    assert evidence['guns']==2 and evidence['max_kw']==40 and evidence['charging_type']=='dc'
    surface=generate_province_heatmap('Chon Buri',year=2026,mode='urban',scenario='base',resolution_km=.25,method='auto')
    assert any(abs(p['lat']-target[0])<surface['lat_step_deg']/2 and abs(p['lon']-target[1])<surface['lon_step_deg']/2 for p in surface['points'])
