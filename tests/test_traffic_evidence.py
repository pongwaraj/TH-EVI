import pytest
from test_competitor_sensitivity import split_request, payload


@pytest.mark.parametrize("lat,lon,level",[(19.17,99.9,"default"),(19.166897,99.910588,"road_proxy")])
def test_sources(lat,lon,level):
    result=split_request(lat=lat,lon=lon).json()
    e=result["evidence"]
    assert e["traffic_basis"]==level
    assert e["station_validation"]=="unverified"
    assert e["direction_basis"]=="assumed_half"
    assert e["volume_sensitivity"][0]["base"]==result["scenarios"][0]["estimated_charging_visits_per_day"]


@pytest.mark.parametrize("lat,limited",[(19.166897,False),(19.166897,True),(19.2,False)])
def test_bands_replay(lat,limited):
    opts=dict(lat=lat,direct_visits=dict(attempts_per_day=2,already_in_road_or_tourism=1),
              scenarios=payload["scenarios"]+[dict(name="second",relative_access_attractiveness=.6,market_multiplier=.8)])
    if limited:
        opts["station"]=dict(payload["station"],operating_hours=.5,demand_in_open_hours_share=.8)
    def run(n):
        return split_request(**opts,pin_traffic=dict(full_days=2,total=n,accessible=n//2)).json()
    e=run(20000)["evidence"]
    assert e["traffic_basis"]=="pin_input" and e["station_validation"]=="unverified"
    for key,n in zip(["low","base","high"],[15000,20000,25000]):
        rows=run(n)["scenarios"]
        assert len(e["volume_sensitivity"])==len(rows)==2
        for band,row in zip(e["volume_sensitivity"],rows):
            assert band[key]==pytest.approx(row["estimated_charging_visits_per_day"])
            assert band["low"]<=band["base"]<=band["high"]


def test_zero_and_override():
    groups={k:dict(share=v,bev_share=0) for k,v in zip(("local","transit","commercial"),(.6,.3,.1))}
    e=split_request(road_groups=groups,tourism=dict(area_share=0)).json()["evidence"]
    assert set(e["bev_overrides"])==set(groups)
    assert e["volume_sensitivity"][0]["high"]==0
