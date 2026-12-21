import pytest
from test_competitor_sensitivity import split_request
from th_evi.venue_screen import screen

opts = dict(occupancy=.6, stay_nights=2, cars_per_room=.8, bev_share=.03,
            eligible_parking=.5, choose_and_charge=.2, overlap=.5)


def test_count_once():
    r = dict(category="hotel", rooms="10", lat="19.17", lon="99.90", osm_vector_id="1", poi_id="a")
    area = screen(19.17,99.9,300,[r,r,dict(r,osm_vector_id="2",rooms=""),dict(r,lat="")])
    assert (area["counts"]["hotel"],area["known_hotels"],area["rooms"]) == (2,1,10)


@pytest.mark.parametrize("lat,lon,rooms",[(19.17,99.9,242),(19.166897,99.910588,72)])
def test_increment(lat,lon,rooms):
    def run(**extra):
        return split_request(lat=lat,lon=lon,**extra).json()["scenarios"][0]
    base = run()["estimated_charging_visits_per_day"]
    assert run(venue_radius_m=300)["estimated_charging_visits_per_day"] == base
    for overlap in [0,.5,1]:
        r = run(venue_radius_m=300,hotel_scenario=dict(opts,overlap=overlap))
        expected = rooms*.6/2*.8*.03*.5*.2*(1-overlap)*.97
        assert r["estimated_charging_visits_per_day"] == pytest.approx(base+expected)
        assert r["served_segments"]["direct"]["sessions"] == pytest.approx(expected)


@pytest.mark.parametrize("args", [dict(venue_radius_m=300,province="เชียงใหม่"),dict(venue_radius_m=300,
    direct_visits=dict(attempts_per_day=1,already_in_road_or_tourism=0)),dict(venue_radius_m=50),
    dict(venue_radius_m=300,hotel_scenario=dict(opts,stay_nights=0)),{},dict(venue_radius_m=1001)])
def test_reject(args):
    assert split_request(**{"hotel_scenario":opts,**args}).status_code == 422
