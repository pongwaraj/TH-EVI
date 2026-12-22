import pytest
from test_competitor_sensitivity import client, endpoint, payload, ids


def simulate(**kwargs):
    response = client.post(endpoint, json={**payload, "market":{}, **kwargs})
    assert response.status_code == 200
    result = response.json()
    return result["assumptions"], result["scenarios"][0]["market"]


def test_weight_changes_both_streams_without_creating_market():
    results = [simulate(competitor_weights=dict.fromkeys(ids,w)) for w in (1,.5,0)]
    base = results[0][1]
    assert base == simulate()[1]
    for (_,old),(a,new) in zip(results,results[1:]):
        assert new["resident_captured"] > old["resident_captured"]
        assert new["road_captured"] > old["road_captured"]
        assert new["station_visits"] > old["station_visits"]
        assert new["allocation"]["rivals"] < old["allocation"]["rivals"]
        for r,b in zip(new["rings"],base["rings"]):
            assert r["market_visits"] == b["market_visits"]
            assert r["rivals"] == b["rivals"]
        assert a["pool"] == results[0][0]["pool"]
    assert simulate()[1] == base


def test_road_distance_does_not_relocate_residents():
    _,base = simulate()
    _,road = simulate(rival_distance="balanced")
    assert road["resident_captured"] == base["resident_captured"]
    assert road["road_captured"] > base["road_captured"]
    _,combined = simulate(rival_distance="balanced",competitor_weights=dict.fromkeys(ids,.5))
    assert combined["resident_captured"] == simulate(competitor_weights=dict.fromkeys(ids,.5))[1]["resident_captured"]
    assert combined["road_captured"] > road["road_captured"]


def test_effective_rating_and_capacity():
    a,market = simulate(station=dict(payload["station"],operating_hours=.5,demand_in_open_hours_share=.9))
    assert all(r["pressure_kw_per_head"] > 0 for r in a["competitors"])
    _,relaxed = simulate(station=dict(payload["station"],operating_hours=.5,demand_in_open_hours_share=.9),
                         competitor_weights=dict.fromkeys(ids,0))
    assert relaxed["station_visits"] == pytest.approx(market["station_visits"])
    assert relaxed["allocation"]["capacity_loss"] > market["allocation"]["capacity_loss"]
