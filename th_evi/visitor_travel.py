"""Travel scenarios, not survey observations. See docs/tourism_model.md."""
import csv
import json
from calendar import isleap
from collections import Counter
from datetime import date, timedelta
from functools import lru_cache
from math import exp
from pathlib import Path

from .site_fleet import site_fleet, site_province
from .competition import distance_km
from .phayao_traffic import coop_proxy

DATA = Path(__file__).resolve().parent.parent / "data"


@lru_cache(maxsize=1)
def sources():
    with (DATA / "visitor_origins_256910.csv").open(encoding="utf8") as f:
        origins = list(csv.DictReader(f))
    return (origins, json.loads((DATA / "kwan_phayao_routes.json").read_text(encoding="utf8")),
            json.loads((DATA / "tourism_calendar.json").read_text(encoding="utf8")))


def day_types(year, options, *, monthly=False):
    holidays = set(sources()[2][str(year)])
    festivals = set(options["festival_dates"])
    days = 365 + isleap(year)
    counts = Counter()
    for i in range(days):
        day = date(year, 1, 1) + timedelta(days=i)
        key = day.strftime("%m-%d")
        group = ("festival" if key in festivals else
                 "holiday" if day.weekday() >= 5 or key in holidays else "weekday")
        counts[(day.month, group) if monthly else group] += 1
    weights = dict(weekday=1., holiday=options["holiday_weight"], festival=options["festival_weight"])
    if monthly:
        months = options["month_weights"]
        if not all(0 <= v <= 100 for v in months) or not any(months):
            raise ValueError("Monthly weights must be 0–100 and not all zero")
        raw = {(m, g): months[m-1] * weights[g] for m, g in counts}
        total = sum(v * counts[k] for k, v in raw.items())
        return {k: dict(days=counts[k], factor=v*days/total) for k, v in raw.items()}
    denominator = sum(counts[k]*v for k, v in weights.items())
    return {k: dict(days=counts[k], factor=v*days/denominator) for k, v in weights.items() if counts[k]}


def leg_state(km, options):
    # Charge en route to 80% when the next leg would breach the 15% reserve.
    # Arriving exactly at reserve does not trigger an extra pre-arrival stop.
    remaining = options["start_soc"] - km * options["kwh_per_km"] / options["battery_kwh"]
    stops = 0
    if remaining < .15 - 1e-12:
        from math import ceil
        increment = options.get("stop_soc", .8) - .15
        stops = ceil((.15 - remaining - 1e-12) / increment)
        remaining += increment * stops
    remaining = max(.15, remaining)
    # Below 55% SOC, increase propensity linearly to 100% at reserve.
    floor = options["charge_probability"]
    return remaining, floor + (1-floor) * max(0., min(1., (.55-remaining)/.40)), stops


def arrival(km, options):
    return leg_state(km, options)[:2]


def travel(province, lat, lon, options, year=2026):
    province = site_province(province)
    origins, routes, _ = sources()
    coop = province == "พะเยา" and bool(coop_proxy(lat, lon))
    records = []
    for item in origins:
        name = item["province"]
        if name == province:
            continue
        km = routes[name] if coop else 1.25 * distance_km(lat, lon, float(item["lat"]), float(item["lon"]))
        cars = int(item["cars"])
        share, source = site_fleet(year, name)
        soc, charge, stops = leg_state(km, options)
        # Inverse distance gravity proxy, replaceable by observed origin shares.
        weight = (options["origin_weights"].get(name, 0) if options["origin_weights"]
                  else cars / max(50., km)**2)
        if weight:
            records.append(dict(province=name, weight=weight, km=km, bev_share=share, fleet_source=source,
                                arrival_soc=soc, probability=charge, enroute_stops=stops))
    total = sum(r["weight"] for r in records)
    if not total:
        raise ValueError("No valid out-of-province origins")
    for r in records:
        r["weight"] /= total
    records.sort(key=lambda r: -r["weight"])
    fleet = sum(r["weight"] * r["bev_share"] for r in records)
    def ev_mean(key):
        return sum(r["weight"]*r["bev_share"]*r[key] for r in records) / fleet if fleet else 0.
    # Entrance/exit detour is additional driving distance for the opposite side.
    mode = options["access_mode"]
    detour = options["detour_km"] if mode == "detour" else None
    if mode == "auto":
        mode, detour = ("mapped_uturn", 1.29) if coop else ("unverified", None)
    if mode == "closed":
        access = 0.
    elif mode == "both":
        access = 1.
    elif mode in ("mapped_uturn", "detour"):
        access = .5 + .5 * exp(-detour / options["detour_scale_km"])
    else:
        access = .5
    return dict(fleet_year=year, traveller_bev_share=fleet, arrival_soc=ev_mean("arrival_soc"),
                enroute_stops=ev_mean("enroute_stops"), charge_rate=ev_mean("probability"), distance_km_mean=ev_mean("km"),
                origins=records, mapped_route=coop, entrance=mode, extra_km=detour,
                accessible_fraction=access)
