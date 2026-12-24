import pytest

from th_evi.airport_demand import inventory, nearby, route
from th_evi.api import SiteDemandPreviewRequest, charging_site_preview
from th_evi.site_demand import ProposedStation


def test_inventory():
    airports = inventory()
    assert len({p['iata'] for p in airports}) == 36
    assert sum(p['year'] == 2025 for p in airports) == 15
    for p in airports:
        assert 5 < p['lat'] < 21 and 97 < p['lon'] < 106
        if p['passengers']:
            assert p in [x for x, _ in nearby(p['lat'], p['lon'])]
    assert not list(nearby(19.166897, 99.910588))
    cnx, km = next(nearby(18.783399, 98.976952))
    assert cnx['passengers'] == 9500000
    assert route(cnx, 18.783399, 98.976952, km)[0] == pytest.approx(2.6769)


def run(province, lat, lon, overlap=.5, **opts):
    return charging_site_preview(SiteDemandPreviewRequest(
        province=province, lat=lat, lon=lon, year=2026, airport_overlap=overlap,
        station=vars(ProposedStation(4, 240, 120, 24, .97, 60, 5, 1)),
        average_session_kwh=30, kernel_radius_km=5, outside_option_weight=1,
        scenarios=[dict(name="base", relative_access_attractiveness=1, market_multiplier=1)],
        public_access_assumed=True, allow_traffic_scenario=True, **opts))


def test_krudam_transfer():
    z = run('Chiang Mai', 18.783399, 98.976952)
    a = z['assumptions']['airport']['sources'][0]
    assert a['iata'] == 'CNX' and a['rivals'] > 0
    r = z['scenarios'][0]
    assert 0 < r['airport_increment'] < a['pool']
    assert r['estimated_charging_visits_per_day'] == pytest.approx(r['airport_before'] + r['airport_increment'])
    b = r['accounting']
    assert b['inferred_choice_pool_connector_kwh_per_day'] == pytest.approx(
        b['existing_stations_after'] + b['outside_after'] + b['proposed_station_served'] + b['capacity_unserved'])
    assert b['proposed_station_served'] == pytest.approx(30*r['estimated_charging_visits_per_day'])


def test_full_overlap_and_non_reference():
    args = ('Phitsanulok', 16.823044, 100.250026)
    r = run(*args)['scenarios'][0]
    old = run(*args, overlap=1)['scenarios'][0]
    assert old['airport_increment'] == 0
    assert r['estimated_charging_visits_per_day'] - old['estimated_charging_visits_per_day'] == pytest.approx(r['airport_increment'])
    assert r['airport_increment'] > 0
