import pytest
from test_market import estimate
from test_competitor_sensitivity import client, endpoint, payload
from th_evi.market import market_allocation


def check(m):
    a = m["allocation"]
    assert min(a.values()) >= 0
    assert a["served"] == m["station_visits"]
    assert a["selected"] == pytest.approx(a["served"]+a["unavailable"]+a["capacity_loss"])
    assert m["rings"][-1]["market_visits"] == pytest.approx(a["rivals"]+a["outside"]+a["selected"])


@pytest.mark.parametrize("transfer", [0,.5,1])
def test_balance(transfer):
    check(estimate(transfer=transfer))
    m = estimate(public_dc_share=0, through_share=0, transfer=transfer)
    check(m)
    assert m["rings"][-1]["market_visits"] == pytest.approx(m["visitor_visits"])
    assert m["allocation"]["served"] == pytest.approx(m["allocation"]["selected"] * .97)


def test_empty_market():
    ring = dict(resident_visits=0, share=0, rival_share=0, market_visits=0, station_visits=0)
    assert sum(market_allocation(ring,0,0,0,1,1).values()) == 0


def test_pressure_and_outside_separate():
    ring = dict(resident_visits=10, share=.2, rival_share=.6, market_visits=20, station_visits=2)
    a = market_allocation(ring,10,.4,2,1,.75)
    assert a == pytest.approx(dict(rivals=10,outside=4,selected=6,unavailable=1.5,capacity_loss=2.5,served=2))


def test_constrained_monthly_service():
    station = dict(payload["station"],operating_hours=.5,demand_in_open_hours_share=.8)
    r = client.post(endpoint,json={**payload,"market":{}, "station":station})
    assert r.status_code == 200
    m = r.json()["scenarios"][0]["market"]
    check(m)
    assert m["allocation"]["capacity_loss"] > 0
