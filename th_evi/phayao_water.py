"""Clip Phayao cells to dry land before scoring and rendering."""
from functools import lru_cache
from pathlib import Path

from shapely import Point, box, contains_xy, from_geojson, prepare


@lru_cache(maxsize=1)
def lake():
    source = Path(__file__).with_name("kwan_phayao.geojson")
    geometry = from_geojson(source.read_text(encoding="utf8"))
    if not geometry.is_valid or geometry.geom_type != "Polygon":
        raise ValueError("Invalid Kwan Phayao shoreline")
    prepare(geometry)
    return geometry


def on_water(row):
    return bool(contains_xy(lake(), float(row["lon"]), float(row["lat"])))


def land_cell(lat, lon, dy, dx):
    """Return a dry sampling point and optional Leaflet multipolygon."""
    water = lake()
    west, south, east, north = water.bounds
    if not (west-dx <= lon <= east+dx and south-dy <= lat <= north+dy):
        return lat, lon, None
    cell = box(lon-dx, lat-dy, lon+dx, lat+dy)
    if not water.intersects(cell):
        return lat, lon, None
    land = cell.difference(water)
    parts = [p for p in getattr(land, "geoms", [land])
             if p.geom_type == "Polygon" and p.area > 0]
    if not parts:
        return None
    if water.covers(Point(lon, lat)):
        sample = max(parts, key=lambda p: p.area).representative_point()
        lat, lon = sample.y, sample.x
    polygons = [[[[y, x] for x, y in ring.coords]
                 for ring in (p.exterior, *p.interiors)] for p in parts]
    return lat, lon, polygons
