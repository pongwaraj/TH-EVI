"""Airport ground transport sensitivity for public DC site previews.

Count only incremental empty repositioning energy. Passenger-carrying
journeys, rental cars and private trips remain in road/visitor demand.
See docs/airport_demand.md for coverage and unmeasured assumptions.
"""
import csv
from functools import lru_cache
from math import exp, sqrt
from pathlib import Path

from .competition import dc_competition_pressure, distance_km
from .site_fleet import site_fleet

DATA = Path(__file__).resolve().parents[1] / "data"
RADIUS = 10.
PARAMS = dict(hired_share=.30, passengers_per_car=1.8, empty_km=6.,
              traction_kwh_km=.18, public_dc_share=.60, overlap=.50,
              detour_factor=1.35, decay_km=5.)


@lru_cache(maxsize=1)
def inventory():
    with (DATA / "airport_demand_th.csv").open(encoding="utf8") as f:
        return tuple(dict(iata=r["iata"], name=r["name"], lat=float(r["lat"]),
                          lon=float(r["lon"]), year=int(r["year"]),
                          passengers=int(r["passengers"])) for r in csv.DictReader(f))


@lru_cache(maxsize=1)
def routes():
    with (DATA / "airport_cnx_routes.csv").open(encoding="utf8") as f:
        return {(round(float(r["lat"]), 5), round(float(r["lon"]), 5)):
                float(r["meters"])/1000 for r in csv.DictReader(f)}


def route(ap, lat, lon, straight):
    if ap["iata"] == "CNX":
        km = routes().get((round(lat, 5), round(lon, 5)))
        if km:
            return km, "osrm_snapshot"
    return straight * PARAMS["detour_factor"], "distance_proxy"


def nearby(lat, lon):
    for ap in inventory():
        km = distance_km(lat, lon, ap["lat"], ap["lon"])
        if km < RADIUS and ap["passengers"] > 0:
            yield ap, km


def weight(km):
    return exp(-(km / PARAMS["decay_km"])**2)


def context(values, kwh, overlap, weights):
    from .spatial import load_competitors_for_province
    lat, lon = values["lat"], values["lon"]
    airports = list(nearby(lat, lon))
    if not airports:
        return []
    fleet, source = site_fleet(values["year"], values["province"])
    rivals = load_competitors_for_province(values["province"], include_nationwide_kml=True)
    coords = {(r.get("station_id") or r.get("name")): r for r in rivals}
    result = []
    for ap, straight in airports:
        km, basis = route(ap, lat, lon, straight)
        # Same power-sharing convention as the rest of TH-EVI, measured
        # from the airport rather than from the proposed site.
        pressure = dc_competition_pressure(ap["lat"], ap["lon"], rivals, 5.)
        existing = 0.
        seen = []
        for item in pressure["contributions"]:
            if not item["pressure"]:
                continue
            r = coords[item["station_id"]]
            x, y = float(r["lat"]), float(r["lon"])
            if any(distance_km(x, y, a, b) < .08 and item["network"] == network
                   for a, b, network in seen):
                continue
            seen.append((x, y, item["network"]))
            road, _ = route(ap, x, y, item["distance_km"])
            existing += (item["pressure"] * weight(road) / weight(item["distance_km"])
                         * weights.get(item["station_id"], 1.))
        p = PARAMS
        trips = ap["passengers"] / (366 if ap["year"] == 2024 else 365) * p["hired_share"] / p["passengers_per_car"]
        energy = trips * fleet * p["empty_km"] * p["traction_kwh_km"] * p["public_dc_share"]
        result.append(dict(**ap, straight_km=straight, road_km=km, distance_basis=basis,
                           estimated_hired_trips=trips, bev_share=fleet, fleet_source=source,
                           competition=existing, rivals=len(seen), gross_empty_kwh=energy,
                           pool=energy * (1-overlap) / kwh))
    return result


def apply_airport(result, values, overlap=.5, weights=None):
    if not result.get("estimate_available"):
        return result
    a = result["assumptions"]
    kwh = a["average_session_kwh"]
    fitted = a.get("fitted_competitor_weights", {})
    airports = context(values, kwh, overlap, {**fitted, **(weights or {})})
    if not airports:
        return result
    a["airport"] = dict(sources=airports, assumptions=dict(PARAMS, overlap=overlap), calibrated=False)
    station = values["station"]
    capacity = station.connector_capacity(kwh) / kwh
    online = station.demand_in_open_hours_share * station.availability
    appeal = max(min(station.max_kw_per_gun, station.total_site_kw/i)*sqrt(i)/120
                 for i in range(1, station.guns+1))
    for row, case in zip(result["scenarios"], values["scenarios"]):
        extra = 0.
        for ap in airports:
            score = appeal * weight(ap["road_km"]) * case["relative_access_attractiveness"]
            share = score / (values["outside_option_weight"] + ap["competition"] + score)
            extra += ap["pool"] * share * online * case["market_multiplier"]
        book = row.get("accounting")
        if book:
            # Transfer from the outside option; don't inflate observed energy.
            extra = min(extra, max(0., book["outside_after"] / kwh))
            book["outside_after"] -= extra*kwh
            book["shifted_from_outside"] += extra*kwh
        original = row["potential_charging_visits_per_day"]
        demand = original + extra
        served = min(capacity, demand)
        row.update(airport_potential=extra, airport_before=original,
                   airport_increment=max(0., served-min(capacity, original)),
                   potential_charging_visits_per_day=demand,
                   estimated_charging_visits_per_day=served,
                   unserved_charging_visits_per_day=max(0., demand-served),
                   site_served_connector_kwh_per_day=served*kwh, capacity_limited=demand>capacity)
        if book:
            row.update(charging_event_equivalents_per_day=served,
                       site_choice_connector_kwh_per_day=demand*kwh)
            book.update(proposed_station_served=served*kwh, capacity_unserved=(demand-served)*kwh)
    return result
