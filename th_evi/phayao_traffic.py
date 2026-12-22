"""Local road context for Phayao. Positions are estimates, not counter GPS."""
import json
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=1)
def counters():
    path = Path(__file__).parent / "static" / "phayao-traffic.json"
    return json.loads(path.read_text(encoding="utf8"))["counters"]


# Route 1 / 1301, ending at 839+617 (DOH procurement-plan-detail/47788).
# OSM via OpenFreeMap 14/12739/7302. The counter is ~2.1 km south.
COOP = (19.166897, 99.910588)


def coop_proxy(lat, lon, dy=0, dx=0):
    """Local frontage or the single heat cell containing the project."""
    y, x = COOP
    if dy and dx:
        if not (lat-dy/2 <= y < lat+dy/2 and lon-dx/2 <= x < lon+dx/2):
            return None
    elif ((lat-y)*111)**2 + ((lon-x)*105)**2 > .05**2:
        return None
    return next((r for r in counters() if r["apply"] and
                 (r["route"], r["km"]) == ("1", "836+967")), None)


def match_counter(lat, lon):
    # Limit influence to the surveyed vicinity and 80 m from the numbered road.
    nearest = None
    best = 0.08 ** 2
    for row in counters():
        if not row["apply"] or ((lat-row["lat"])*111)**2 + ((lon-row["lon"])*105)**2 > .8**2:
            continue
        for line in row["lines"]:
            for a, b in zip(line, line[1:]):
                x, y = (lat-a[0])*111, (lon-a[1])*105
                dx, dy = (b[0]-a[0])*111, (b[1]-a[1])*105
                t = max(0, min(1, (x*dx+y*dy)/(dx*dx+dy*dy or 1)))
                distance = (x-t*dx)**2 + (y-t*dy)**2
                if distance < best:
                    nearest, best = row, distance
    return nearest


@lru_cache(maxsize=1)
def passenger_counts():
    """Join only unique province, route, chainage and all-vehicle total matches."""
    import csv
    path = Path(__file__).resolve().parents[1] / "data" / "aadt_2568.csv"
    counts = {}
    with path.open(encoding="utf-8-sig") as stream:
        for row in csv.reader(stream):
            if len(row) < 20 or row[19].strip() != "พะเยา":
                continue
            key = row[0].strip(), row[3].strip(), int(row[14])
            cars = int(row[4]) + int(row[5])
            counts[key] = cars if key not in counts and 0 < cars <= key[2] else None
    return counts


def road_context(lat, lon, proxy=None):
    """Return a matched frontage or the nearest usable counter as context only."""
    from .competition import distance_km
    from .phayao_destination import shoreline
    from shapely.geometry import Point

    matched = proxy or match_counter(lat, lon)
    counts = passenger_counts()
    references = []
    for row in counters():
        cars = counts.get((row["route"], row["km"], row["aadt"]))
        if not row["apply"] or not cars:
            continue
        km = distance_km(lat,lon,row["lat"],row["lon"])
        references.append(dict(route=row["route"], km=row["km"], distance_km=km,
                               passenger_aadt=cars, total_aadt=row["aadt"],
                               matched=row == matched))
    reference = min(references, key=lambda r: (not r["matched"],r["distance_km"]), default=None)
    shore_m = round(shoreline().distance(Point(lon*105200,lat*110700)))
    return dict(counter=reference, shore_m=shore_m,
                link="section" if proxy else "road" if reference and reference["matched"] else "unmatched")
