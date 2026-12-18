"""Subdistrict display boundaries for the Chiang Mai screening surface."""
from functools import lru_cache
import json
from pathlib import Path

from shapely import contains_xy, prepare
from shapely.geometry import shape


@lru_cache(maxsize=1)
def tambons():
    source = Path(__file__).resolve().parents[1] / "data/san_sai_tambons.geojson"
    result = {}
    for feature in json.loads(source.read_text(encoding="utf8"))["features"]:
        polygon = shape(feature["geometry"])
        prepare(polygon)
        result[feature["properties"]["name_th"]] = polygon
    return result


def tambon(lat, lon):
    if 18.78 <= lat <= 19.11 and 98.93 <= lon <= 99.14:
        return next((name for name, g in tambons().items() if contains_xy(g, lon, lat)), None)
    return None
