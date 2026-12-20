import pytest
from shapely.geometry import Point, shape
from th_evi.api import VisitorOptions
from th_evi.tourism import catchments, visitor_mix
from th_evi.visitor_area import map_sites
from th_evi.phayao_water import lake


def mix(lat=19.178148, lon=99.888549, **kw):
    return visitor_mix("Phayao", lat, lon, VisitorOptions(area_mode=True, **kw).model_dump())


def test_area_boundaries():
    site = next(s for s in map_sites("พะเยา", catchments("พะเยา")) if s["tier"] == "landmark")
    assert shape(site["shore_area"]).covers(Point(99.9, 19.17))
    assert shape(site["frontage"]).is_valid
    assert 4 < mix(19.17, 99.9)["shore_km"] < 4.5
    water = lake().representative_point()
    with pytest.raises(ValueError, match="water"):
        mix(water.y, water.x)


def test_shared_pool_and_override():
    full = mix()
    entries = full["matched_sites"]
    assert len(entries) == 2
    assert full["allocated_share"] == max(s["raw_share"] for s in entries)
    separate = mix(poi_overlap=0)
    assert separate["allocated_share"] == pytest.approx(sum(s["raw_share"] for s in entries))
    assert mix(poi_overlap=.5)["visitor_cars_daily"] == pytest.approx(
        (full["visitor_cars_daily"] + separate["visitor_cars_daily"])/2)
    assert mix(area_share=.2, poi_overlap=0)["allocated_share"] == pytest.approx(.2)
    assert mix(area_share=0)["visitor_cars_daily"] == 0


def test_distribution_is_not_an_extra_lake_allocation():
    for lat, lon in [(19.17,99.9), (19.166897,99.910588)]:
        m = mix(lat,lon)
        assert 0 < m["allocated_share"] < .3
        assert m["visitor_cars_daily"] == pytest.approx(
            m["annual_visitors"]/365*m["allocated_share"]*.7/2.5)
    assert mix(19.65,100.36)["allocated_share"] == pytest.approx(.1)
    assert mix(19.52,100.3) is None
