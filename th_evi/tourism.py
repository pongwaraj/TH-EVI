"""Annual visitor mix for sites inside a tourism POI catchment.

NSO table 17.1 pp. 159-162, 2568, Ministry of Tourism and Sports.
https://www.nso.go.th/nsoweb/storage/file_or_link/2026/20261104110045_65657.pdf#page=191
All calendar days are included. Never add holiday counts a second time.
"""
import csv
from functools import lru_cache
from pathlib import Path

from .competition import distance_km
from .site_fleet import site_province as canonical_province_name
from .poi_policy import poi_rule
from .visitor_travel import day_types, sources
from .visitor_scenarios import journey_mix, group_daily
from datetime import datetime
from math import isfinite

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
        pid = p.get("poi_id")
        tier = ("landmark" if pid == "kwan_phayao_lakefront" else
                "attraction" if kind in {"tourism", "tourist_attraction"} else "local")
        sites.setdefault((round(lat, 4), round(lon, 4)), dict(
            name=p.get("name") or kind, tier=tier, lat=lat, lon=lon, radius_km=radius))
    return list(sites.values())


def visitor_mix(province, lat, lon, options):
    sites = catchments(province)
    rates = {"landmark": .30, "attraction": .10, "local": .05}
    if options.get("area_mode") and sites:
        from .visitor_area import area_mix
        name = canonical_province_name(province)
        return area_mix(name, sites, lat, lon, options, annual_counts()[name], rates)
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
    # Explicit scenario overrides are site-specific. Default shares sum to <=1.
    share = options["area_share"]
    if share is None:
        share = rates[site["tier"]] / max(1., sum(rates[s["tier"]] for s in sites))
    cars = visitors / 365 * share * (1 - ratio**2) * options["car_share"] / options["occupancy"]
    return dict(**site, distance_km=km, annual_visitors=visitors, year_be=2568,
                allocated_share=share, visitor_cars_daily=cars, **options)


def apply_mix(result, values, options):
    mix = visitor_mix(values["province"], values["lat"], values["lon"], options)
    if not mix:
        return result
    province = canonical_province_name(values["province"])
    known = {r["province"] for r in sources()[0]}
    if province in options["origin_weights"] or any(
        k not in known or not isfinite(v) or not 0 <= v <= 1e9
        for k, v in options["origin_weights"].items()
    ):
        raise ValueError("Invalid origin shares")
    for day in options["festival_dates"]:
        if datetime.strptime("2000-" + day, "%Y-%m-%d").strftime("%m-%d") != day:
            raise ValueError("invalid date")
    mix.update(journey_mix(province, values, options))
    monthly = bool(options.get("month_weights"))
    periods = day_types(values["year"], options, monthly=monthly)
    days = sum(p["days"] for p in periods.values())
    a = result["assumptions"]
    a["tourism"] = mix
    station = values["station"]
    kwh = a["average_session_kwh"]
    capacity = station.connector_capacity(kwh) / kwh
    cars = mix["visitor_cars_daily"] * 365 / days
    visitor_pool = cars * mix["accessible_fraction"] * mix["traveller_bev_share"] * mix["charge_rate"]
    mix.update(accessible_cars=cars * mix["accessible_fraction"], visitor_pool=visitor_pool,
               visitor_cars_daily=cars)
    observed = result.get("method") != "traffic_scenario"
    mix["observed_reference"] = observed
    if not observed:
        # Replace only the baseline contribution already inside the counted flow.
        overlap = min(a["flow"], cars * options["overlap"])
        local = (a["flow"] - overlap) * a["direction"] * a["fleet_share"] * a["probability"]
        mix.update(overlap_cars=overlap, remaining_road_cars=a["flow"] - overlap,
                   road_pool_after_overlap=local, baseline_pool=a["pool"],
                   pool_delta=local + visitor_pool - a["pool"])
        a["pool"] = local + visitor_pool
    for row, case in zip(result["scenarios"], values["scenarios"]):
        before = row["estimated_charging_visits_per_day"]
        if observed:
            # Reference sales include visitors. Attribute part of the existing
            # pool, never increase its annual energy from a second data source.
            demand = row["potential_charging_visits_per_day"]
            total_pool = row["accounting"]["inferred_choice_pool_connector_kwh_per_day"] / kwh
            tourist = demand * min(1., visitor_pool / total_pool) if total_pool else 0.
            resident = demand - tourist
        else:
            scale = (row["choice_share"] * station.availability * station.demand_in_open_hours_share
                     * case["market_multiplier"])
            resident, tourist = local * scale, visitor_pool * scale
            if "direct_visits" in a:
                resident += a["direct_visits"]["potential_per_day"]
                row["nonvisitor_potential"] = resident
            resident += row.get("airport_potential", 0.)
            demand = resident + tourist
        daily = {}
        served = tourist_served = incremental = 0.
        for label, period in periods.items():
            incoming = tourist * period["factor"]
            total = resident + incoming
            visits = min(capacity, total)
            incremental += (visits - min(capacity, max(0., total-row.get("airport_potential", 0.)))) * period["days"] / days
            portion = visits * incoming / total if total else 0.
            daily[label] = dict(**period, visits=visits, tourist_visits=portion,
                                potential=total, kwh=visits*kwh)
            served += visits * period["days"] / days
            tourist_served += portion * period["days"] / days
        served = min(served, demand)
        if "airport_potential" in row:
            row["airport_increment"] = max(0., incremental)
        if observed:
            # Keep energy accounting closed when peaks exceed service capacity.
            book = row["accounting"]
            book.update(proposed_station_served=served*kwh, capacity_unserved=(demand-served)*kwh)
            row.update(charging_event_equivalents_per_day=served,
                       unserved_charging_visits_per_day=max(0., demand-served))
        if not observed:
            row["unserved_charging_visits_per_day"] = max(0., demand - served)
        limited = any(v["potential"] > capacity for v in daily.values())
        if monthly:
            row["months"] = group_daily(daily, 0)
            daily = group_daily(daily, 1)
        row.update(tourism_delta=served - before, tourist_visits=tourist_served,
                   day_types=daily, potential_charging_visits_per_day=demand,
                   estimated_charging_visits_per_day=served, site_served_connector_kwh_per_day=served*kwh,
                   capacity_limited=limited)
    return result
