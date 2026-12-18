from th_evi import executive
from th_evi.executive import Location
from fastapi.testclient import TestClient
from th_evi.api import app

def test_project_scenario_is_conditional_and_local():
    client = TestClient(app)
    r = client.post('/api/executive/analyze', json={'lat':18.978144,'lon':98.981537,'province':'Chiang Mai','resolution_km':.5})
    assert r.status_code == 200
    d=r.json()
    assert d['planned_project']['status']=='planned'
    assert d['planned_project']['retail_units']==38
    assert d['planned_project']['demand_scenarios']=={'low':8,'base':12,'best':18}
    assert d['status']=='low_relevance' and d['net']<=6
    other=client.post('/api/executive/analyze', json={'lat':18.92052,'lon':98.99385,'province':'Chiang Mai','resolution_km':.5})
    assert other.status_code==200 and other.json()['planned_project'] is None
