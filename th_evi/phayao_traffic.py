"""Local road context for Phayao. Positions are estimates, not counter GPS."""
import json
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=1)
def counters():
    path = Path(__file__).parent / "static" / "phayao-traffic.json"
    return json.loads(path.read_text(encoding="utf8"))["counters"]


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
