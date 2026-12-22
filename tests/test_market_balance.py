import pytest
from th_evi.market import serve_periods
from test_competitor_sensitivity import split_request, payload, client, endpoint


def test_cap_by_month_before_averaging():
    calendar={(1,'weekday'):dict(days=10,factor=2.),(2,'weekday'):dict(days=10,factor=0.)}
    total, served, periods=serve_periods(1,1,4,6,calendar)
    assert total==pytest.approx(4)
    assert served==pytest.approx(dict(resident=.8,through=.8,visitor=2.4))
    assert periods['weekday']['visits']==pytest.approx(4)


@pytest.mark.parametrize('share',[0,.5,1])
def test_use_only_explicit_transit(share):
    r=split_request(market=dict(transit_only=True,through_share=share)).json()
    m=r['scenarios'][0]['market']
    assert m['through_visits']==pytest.approx(r['assumptions']['road_groups']['transit']['pool'])
    for ring in m['rings']:
        assert sum(ring['served'].values())==pytest.approx(ring['station_visits'])
        assert 0<=ring['station_fraction']<=1


def test_require_groups():
    assert client.post(endpoint,json=dict(payload,market=dict(transit_only=True))).status_code==422


def test_transfer_does_not_create_market():
    def run(t):
        return split_request(market=dict(transfer=t)).json()['scenarios'][0]['market']
    x,y=run(0),run(1)
    assert x['rings'][1]['market_visits']==pytest.approx(y['rings'][1]['market_visits'])
    assert x['station_visits']==pytest.approx(y['no_transfer'])


def test_no_demand():
    total,served,_=serve_periods(0,0,0,1,{'average':dict(days=365,factor=1)})
    assert total==sum(served.values())==0
