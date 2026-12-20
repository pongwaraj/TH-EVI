"""Annual visitor mix for sites inside a tourism POI catchment.

NSO table 17.1 pp. 159-162, 2568, Ministry of Tourism and Sports.
https://www.nso.go.th/nsoweb/storage/file_or_link/2026/20261104110045_65657.pdf#page=191
All calendar days are included. Never add holiday counts a second time.
"""
import csv
from functools import lru_cache
from pathlib import Path

from .competition import distance_km
from .constants import canonical_province_name
from .poi_policy import poi_rule

CATEGORIES = {"tourism", "market_tourism", "tourism_museum", "tourist_attraction"}


@lru_cache(maxsize=1)
def annual_counts():
    counts = {}
    path = Path(__file__).resolve().parent.parent / "data/tourism_visitors_2568.csv"
    with path.open(encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            for name in (row["province"], row["name_en"]):
                counts[name] = int(row["visitors"])
    return counts


def catchments(province):
    from .spatial import load_pois_for_province
    if not annual_counts().get(canonical_province_name(province)):
        return []
    sites = {}
    for p in load_pois_for_province(province):
        kind = p.get("category")
        if kind not in CATEGORIES:
            continue
        try:
            lat, lon = float(p["lat"]), float(p["lon"])
        except (KeyError, TypeError, ValueError):
            continue
        if not (5 <= lat <= 21 and 97 <= lon <= 106):
            continue
        radius = poi_rule("tourism" if kind == "tourist_attraction" else kind).radius_km
        sites.setdefault((round(lat, 4), round(lon, 4)), dict(
            name=p.get("name") or kind, lat=lat, lon=lon, radius_km=radius))
    return list(sites.values())


def visitor_mix(province, lat, lon, options):
    sites = catchments(province)
    # One catchment per candidate. Overlapping destinations do not stack.
    best = None
    for site in sites:
        km = distance_km(lat, lon, site["lat"], site["lon"])
        ratio = km / site["radius_km"]
        if ratio < 1 and (best is None or ratio < best[0]):
            best = (ratio, site, km)
    if not best:
        return None
    ratio, site, km = best
    visitors = annual_counts()[canonical_province_name(province)]
    # Cap allocations across sparse provincial inventories; not a POI headcount.
    share = min(options["area_share"], 1 / len(sites))
    cars = visitors / 365 * share * (1 - ratio**2) * options["car_share"] / options["occupancy"]
    return dict(**site, distance_km=km, annual_visitors=visitors, year_be=2568,
                allocated_share=share, visitor_cars_daily=cars, **options)


def apply_mix(result, values, options):
    mix = visitor_mix(values["province"], values["lat"], values["lon"], options)
    if not mix:
        return result
    a = result["assumptions"]
    a["tourism"] = mix
    if result.get("method") != "traffic_scenario":
        # Observed station sales already contain visitors. Do not stack demand.
        mix["observed_reference"] = True
        return result
    station = values["station"]
    kwh = a["average_session_kwh"]
    # Replace baseline trip propensity for a subset of AADT; never add traffic.
    cars = min(a["flow"], mix["visitor_cars_daily"]) * a["direction"]
    ev = cars * a["fleet_share"]
    extra = ev * (mix["charge_probability"] - a["probability"])
    mix.update(accessible_cars=cars, visitor_pool=ev * mix["charge_probability"],
               pool_delta=extra, baseline_pool=a["pool"])
    a["pool"] += extra
    capacity = station.connector_capacity(kwh) / kwh
    for row, case in zip(result["scenarios"], values["scenarios"]):
        scale = (row["choice_share"] * station.availability * station.demand_in_open_hours_share
                 * case["market_multiplier"])
        demand = a["pool"] * scale
        served = min(capacity, demand)
        row.update(tourism_delta=served - row["estimated_charging_visits_per_day"],
                   tourist_visits=served * mix["visitor_pool"] / a["pool"] if a["pool"] else 0,
                   potential_charging_visits_per_day=demand, estimated_charging_visits_per_day=served,
                   site_served_connector_kwh_per_day=served*kwh, capacity_limited=demand > capacity)
    return result
