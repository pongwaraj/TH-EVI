import pytest
from test_competitor_sensitivity import split_request

counts = dict(full_days=2,total=20000,accessible=8000)


@pytest.mark.parametrize('accessible',[0,8000,20000])
def test_access_once(accessible):
    r=split_request(pin_traffic=dict(counts,accessible=accessible),tourism=dict(area_share=0)).json()
    a=r['assumptions']
    assert a['flow']==10000 and a['original_traffic']['flow']==15385
    assert a['pool']==pytest.approx(accessible/2*a['fleet_share']*a['probability'])
    assert a['source']=='user_pin_counts'


def test_replay():
    base=split_request().json()
    full=split_request(pin_traffic=dict(full_days=2,total=30770,accessible=15385)).json()
    assert base['scenarios']==full['scenarios']
    assert full['assumptions']['tourism']['overlap_cars']>0


@pytest.mark.parametrize('bad',[dict(total=0),dict(full_days=0),dict(accessible=20001),dict(total=5.5),dict(accessible=-1)])
def test_bad(bad):
    assert split_request(pin_traffic={**counts,**bad}).status_code==422


def test_reference():
    assert split_request(province='เชียงใหม่',pin_traffic=counts).status_code==422
