import pytest
from th_evi import spatial
from th_evi.heatmap import generate_province_heatmap
from th_evi.competition import competitor_evidence

@pytest.mark.parametrize('res',[1,.5,.25])
def test_bangsaen_tourism_surface_and_connector_evidence(res):
    pois=spatial.load_pois_for_province('Chon Buri')
    assert {'bangsaen_aquarium','bangsaen_laemtong','bangsaen_beach','bangsaen_laem_thaen','bangsaen_sam_muk'} <= {p['poi_id'] for p in pois}
    stations=spatial.load_competitors_for_province('Chon Buri',False)
    station=next(s for s in stations if s['station_id']=='bs_pea_t54_it3_3822_318')
    item=competitor_evidence(station)
    assert item['guns']==4 and item['compatible_guns']==2 and item['max_kw']==50
    d=generate_province_heatmap('Chon Buri',year=2026,scenario='base',mode='urban',resolution_km=res,method='auto')
    p=next(p for p in d['points'] if abs(p['lat']-13.285898)<d['lat_step_deg']/2 and abs(p['lon']-100.928058)<d['lon_step_deg']/2)
    assert p['demand_score']>0 and p['net_opportunity_score']>=0
