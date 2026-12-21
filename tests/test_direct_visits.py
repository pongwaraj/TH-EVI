import pytest
from test_competitor_sensitivity import split_request, client, endpoint, payload


def simulate(n, overlap, **options):
    return split_request(direct_visits=dict(attempts_per_day=n, already_in_road_or_tourism=overlap), **options)


@pytest.mark.parametrize("n,overlap", [(0,0),(4,4),(4,1)])
@pytest.mark.parametrize("lat", [19.166897, 19.2])
def test_direct_site_choice_and_overlap(n, overlap, lat):
    base = split_request(lat=lat).json()["scenarios"][0]
    row = simulate(n, overlap, lat=lat).json()["scenarios"][0]
    extra = (n-overlap)*.97
    assert row["estimated_charging_visits_per_day"] == pytest.approx(base["estimated_charging_visits_per_day"]+extra)
    assert row["served_segments"]["direct"]["sessions"] == pytest.approx(extra)
    assert row["choice_share"] == base["choice_share"]


def test_shared_capacity():
    station = dict(payload["station"], operating_hours=.5, demand_in_open_hours_share=.8)
    result = simulate(12, 2, station=station).json()
    row = result["scenarios"][0]
    assert row["capacity_limited"]
    assert result["assumptions"]["direct_visits"]["potential_per_day"] == pytest.approx(7.76)
    parts = row["served_segments"]
    assert sum(p["sessions"] for p in parts.values()) == pytest.approx(row["estimated_charging_visits_per_day"])
    assert sum(p["kwh"] for p in parts.values()) == pytest.approx(row["site_served_connector_kwh_per_day"])
    assert 0 < parts["direct"]["sessions"] < 7.76
    assert parts["overnight"]["sessions"]+parts["day_trip"]["sessions"] == pytest.approx(row["tourist_visits"])


def test_guards():
    assert simulate(1,2).status_code == 422
    assert simulate(-1,0).status_code == 422
    assert simulate(1,0,province="เชียงใหม่").status_code == 422
    assert split_request(direct_visits={"attempts_per_day":2}).status_code == 422
    assert client.post(endpoint,json=dict(payload,direct_visits=dict(attempts_per_day=2,already_in_road_or_tourism=0))).status_code == 422
