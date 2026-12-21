"""Phayao screening only. No inferred traffic per restaurant or POI."""
import csv
from functools import lru_cache
from pathlib import Path

from .competition import distance_km
from .phayao_destination import ALIASES
from .phayao_water import on_water
from .poi_groups import business_group


@lru_cache(maxsize=1)
def inventory():
    path = Path(__file__).resolve().parents[1] / "data/poi_phayao_business.csv"
    with path.open(encoding="utf-8-sig") as f:
        return tuple(r for r in csv.DictReader(f) if r["lat"] and r["lon"])


def screen(lat, lon, radius_m, rows=None):
    counts = dict(hotel=0, restaurant=0, cafe=0, leisure=0)
    rooms = known = 0
    seen = set()
    for r in inventory() if rows is None else rows:
        group = business_group(r)
        if group not in counts or not r["lat"] or not r["lon"]:
            continue
        if distance_km(lat, lon, float(r["lat"]), float(r["lon"])) * 1000 > radius_m or on_water(r):
            continue
        key = r["osm_vector_id"] or r["poi_id"]
        key = ALIASES.get(key, key)
        if key in seen:
            continue
        seen.add(key)
        counts[group] += 1
        if group == "hotel" and r["rooms"].isdigit() and int(r["rooms"]) > 0:
            known += 1
            rooms += int(r["rooms"])
    return dict(counts=counts, known_hotels=known, rooms=rooms, radius_m=radius_m,
                source="poi_phayao_business.csv", distance="straight_line", verified=False)


def hotel_attempts(area, options):
    # New arrivals per day, not occupied room-nights. Parking eligibility
    # includes access and enough dwell for the intended charging session.
    cars = area["rooms"] * options["occupancy"] / options["stay_nights"] * options["cars_per_room"]
    gross = cars * options["bev_share"] * options["eligible_parking"] * options["choose_and_charge"]
    return dict(attempts_per_day=gross, already_in_road_or_tourism=gross * options["overlap"])
