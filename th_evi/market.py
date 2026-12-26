"""Fixed vintage 2026 catchment comparison. See docs/market_calibration.md."""
import csv
from functools import lru_cache
from pathlib import Path
from math import cos, radians, sqrt, isfinite
import numpy as np

from .competition import competitor_evidence, distance_km
from .spatial import load_competitors_for_province

DATA = Path(__file__).resolve().parent.parent / "data"
META = (18.8222883, 99.0424964)
META_ID = "tce_ev_meta_mall"


def read(name):
    with (DATA / name).open(encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream))


@lru_cache(maxsize=1)
def grid():
    with np.load(DATA / "market_2025.npz", allow_pickle=False) as archive:
        x, y, zones, raw, labels = (archive[k] for k in ("x","y","zones","weights","labels"))
    census = {r["province"]: r for r in read("evhub_dopa_population_2568.csv") if r["area_type"]=="province"}
    fleet = {r["province"]: r for r in read("visitor_origins_256910.csv")}
    for row in read("evhub_dlt_fleet_2569_11.csv"):
        if row["vehicle_segment"] == "ror1_passenger_car":
            fleet[row["province"]] = row
    totals = np.bincount(zones.ravel(), weights=raw.ravel())
    factors = np.zeros((len(labels), 3))
    for code, name in enumerate(labels[1:], 1):
        factors[code] = np.array([float(census[name]["population"]), float(census[name]["households"]),
                                  float(fleet[name]["bev"])]) / totals[code]
    return x, y, zones, raw, factors, labels


def population(lat, lon):
    x, y, zones, raw, factors, labels = grid()
    scale = 111.195 * cos(radians(lat))
    iy, ix = np.nonzero((np.hypot((x-lon)*scale, (y[:,None]-lat)*111.195) <= 10) & (raw>0))
    code = zones[iy,ix]
    quantities = raw[iy,ix,None] * factors[code]
    return x[ix], y[iy], quantities, sorted(set(labels[code].tolist()))


def utility(kw, guns):
    return kw / 120 * sqrt(guns)


def inventory(lat, lon, provinces, exclude=None, weights=None):
    sites = []
    seen = set()
    for province in provinces:
        for r in load_competitors_for_province(province):
            try:
                a, b = float(r["lat"]), float(r["lon"])
            except (KeyError, ValueError, TypeError):
                continue
            if not isfinite(a+b) or abs(a-lat)>.19 or abs(b-lon)>.21:
                continue
            d = distance_km(lat,lon,a,b)
            if d>19 or (exclude and r.get("station_id")==exclude):
                continue
            e = competitor_evidence(r)
            key = (r.get("station_id") or (a,b,e["network"]))
            if not e["direct_dc_eligible"] or key in seen:
                continue
            seen.add(key)
            if any(n==e["network"] and distance_km(a,b,i,j)<.06 for i,j,n,*_ in sites):
                continue
            strength = utility(e["pressure_kw_per_head"], e["compatible_guns"] or 1)
            strength *= (weights or {}).get(e["station_id"], 1.)
            sites.append((a,b,e["network"],d,strength,e["station_id"]))
    return sites


def field(lat, lon, radius=3., outside=1., exclude=None, weights=None):
    x,y,quantities,provinces = population(lat,lon)

    scale = 111.195*cos(radians(lat))
    def km(a,b):
        return np.hypot((x-b)*scale,(y-a)*111.195)
    distance = km(lat,lon)
    sites = inventory(lat,lon,provinces,exclude,weights)
    other = np.full(len(x),float(outside))
    for a,b,_,_,strength,_ in sites:
        other += strength*np.exp(-(km(a,b)/radius)**2)
    return distance, quantities, sites, np.exp(-(distance/radius)**2)/other


def capture(surface, appeal):
    distance, quantities, sites, odds = surface
    candidate = appeal*odds
    probability = candidate/(candidate+1)
    rings=[]
    for limit in (5,10):
        mask=distance<=limit
        people, homes, cars = quantities[mask].sum(axis=0)
        reach = float(np.dot(quantities[mask,2],probability[mask]))
        rings.append(dict(radius=limit,population=round(people),households=round(homes),
                          bev=float(cars), rivals=sum(int(s[3]<=limit) for s in sites),
                          effective_bev=reach, share=reach/float(cars) if cars else 0.))
    return rings


@lru_cache(maxsize=1)
def calibration():
    from datetime import date, timedelta
    import json
    ops = json.loads((DATA/"meta_mall_operations_20261217.json").read_text())
    observed = json.loads((DATA/"meta_mall_market_counts.json").read_text())
    dates = [str(date(2026,11,13)+timedelta(days=i)) for i in range(35)]
    counts = [observed[k] for k in dates]
    train, test = sum(counts[:21])/21, sum(counts[21:])/14
    # The customer dashboard omits anonymous sessions. Use energy only from
    # the fully reconciled training window; retain ALL eligible visit counts.
    sample = ops["train"]
    for window, keys in ((sample, dates[:21]), (ops["holdout"], dates[21:])):
        if (window["start"] != keys[0] or window["end"] != keys[-1]
                or window["orders"] != sum(observed[k] for k in keys)
                or window["energy_sample_orders"] + window["unknown_customer_orders"] != window["orders"]):
            raise ValueError("Meta Mall reference periods do not reconcile")
    if ops["station"] != "Meta Mall" or sample["unknown_customer_orders"] or sample["energy_sample_kwh"] <= 0:
        raise ValueError("Incomplete reference energy coverage")
    energy = sample["energy_sample_kwh"] / sample["orders"]
    # Fit one choice coefficient to aggregate daily energy, not individual vehicles.
    surface = field(*META, exclude=META_ID)
    ref_power = utility(720/6,6)
    def solve(orders):
        target = orders*energy
        lo,hi = 0.,1e6
        for _ in range(50):
            mid = (lo+hi)/2
            delivered = capture(surface, ref_power*mid)[1]["effective_bev"] * 1.75
            if delivered < target:
                lo = mid
            else:
                hi = mid
        if abs(delivered-target) > .01:
            raise ValueError("Meta Mall calibration outside reference market")
        return mid
    train_factor = solve(train)
    prediction = capture(surface, ref_power*train_factor)[1]["effective_bev"] * 1.75 / energy
    return dict(rivals_5km=sum(int(s[3] <= 5) for s in surface[2]),
                rivals_10km=sum(int(s[3] <= 10) for s in surface[2]),
                orders=sum(counts), days=len(counts), mean_orders=sum(counts)/35,
                observed_kwh_per_order=energy, train_factor=train_factor,
                energy_sample=sample, holdout_unknown_orders=ops["holdout"]["unknown_customer_orders"],
                holdout_actual=test, holdout_prediction=prediction,
                holdout_error_pct=100*(prediction-test)/test,
                multiplier=solve(sum(counts)/len(counts)))


def diversion(lat, lon, surface, radius, outside, appeal, arrivals, rivals, road_pressure):
    """Allocate served visits to alternatives in a no-proposal counterfactual.

    Conditional on selecting the proposed site, the next choice is proportional
    to each existing alternative's weight. Keep the outside option separate.
    """
    distance, quantities, sites, odds = surface
    x, y, _, _ = population(lat, lon)
    other = np.full(len(x), float(outside))
    strength = {}
    for a,b,_,_,weight,key in sites:
        d2 = ((x-b)*111.195*cos(radians(lat)))**2 + ((y-a)*111.195)**2
        strength[key] = weight*np.exp(-d2/radius**2)
        other += strength[key]
    chosen = quantities[:,2]*appeal*odds/(1+appeal*odds)
    local, through, tourist = arrivals
    allocation = chosen * (local / chosen.sum() if chosen.sum() else 0.) / other
    rows = []
    for c in rivals:
        key = c["station_id"]
        share = c["scenario_pressure"]*c["weight"]/(outside+road_pressure)
        home = float(np.dot(allocation,strength[key])) if key in strength else 0.
        rows.append(dict(station_id=key, name=c["name"], network=c["network"],
                         local=home, through=through*share, visitor=tourist*share,
                         visits=home+(through+tourist)*share))
    unlisted = float(sum(np.dot(allocation,w) for k,w in strength.items()
                         if k not in {r["station_id"] for r in rows}))
    nonstation = float(allocation.sum())*outside+(through+tourist)*outside/(outside+road_pressure)
    return dict(stations=rows, other_stations=unlisted, outside=nonstation,
                local=local, through=through, visitor=tourist)


@lru_cache(maxsize=1)
def cold_panel():
    import json
    return json.loads((DATA/"cold_sites_20261105.json").read_text(encoding="utf8"))


def panel_comparison(raw, kw, capacity):
    """Independent diagnostic only. Never multiply an already transferred estimate."""
    from .demand_calibration import fit, calibrated
    if not 30 <= kw <= 720:
        return None
    panel = cold_panel()
    def estimate(omit=None):
        coefficients = fit([v for k,v in panel.items() if k != omit])
        return min(capacity, calibrated(raw, kw, coefficients))
    return dict(raw=raw, candidate=estimate(),
                leave_one_out={k:estimate(k) for k in panel})


def market_preview(result, values, options, *, reference=None, exclude_station=None):
    """Attach an independent market scenario. Do not sum the nested disks."""
    from .traffic_preview import queue, sizing
    lat,lon = values["lat"],values["lon"]
    station = values["station"]
    kwh = result["assumptions"]["average_session_kwh"]
    ref = calibration() if reference is None else reference
    surface = field(lat, lon, values["kernel_radius_km"], values["outside_option_weight"],
                    exclude_station or (META_ID if distance_km(lat,lon,*META)<.075 else None),
                    {c["station_id"]:c["weight"] for c in result["assumptions"].get("competitors",[])
                     if "weight" in c})
    if not len(surface[0]):
        return result
    per_car = options["daily_km"]*.18*options["public_dc_share"]/.90
    strength = utility(min(station.max_kw_per_gun,station.total_site_kw/station.guns),station.guns)
    has_traffic = result["method"] == "traffic_scenario"
    a = result["assumptions"]
    mix = a.get("tourism") or {}
    # Only use mapped, nonlocal origins for unsegmented traffic. The origin
    # distribution is a proxy, not an observed roadside plate survey.
    local_share = a.get("fleet_share")
    use_mix = bool(has_traffic and options["origin_mix"] and mix.get("mapped_route")
                   and not a.get("road_groups") and mix.get("origins"))
    fleet = mix["traveller_bev_share"] if use_mix else local_share
    destination = options["destination_cars"]*options["destination_rate"]*(1-options["destination_overlap"])
    # Incremental member attempts per calendar day, before capacity and uptime.
    members = options["members"]*options["monthly_visits"]*(1-options["member_overlap"])/30
    destination += members
    if (destination or options["local_bev"] is not None) and (not has_traffic or a.get("road_groups")):
        raise ValueError("Venue inputs require an unsegmented traffic market")
    base_bev = float(surface[1][:,2].sum())
    if options["local_bev"] is not None:
        if not base_bev:
            raise ValueError("No residential grid for this location")
        surface[1][:,2] *= options["local_bev"]/base_bev
    capacity = station.connector_capacity(kwh)/kwh
    for row,case in zip(result["scenarios"], values["scenarios"]):
        appeal = strength*case["relative_access_attractiveness"]
        operating = station.availability*station.demand_in_open_hours_share
        factor = case["market_multiplier"]
        visitor = mix.get("visitor_pool",0.) if has_traffic else 0.
        traffic = max(0.,a["pool"]-visitor) if has_traffic else 0.
        if use_mix:
            traffic = mix["remaining_road_cars"]*a["direction"]*fleet*a["probability"]
        road_share = row.get("choice_share",0.)
        through = traffic*options["through_share"]
        airport = row.get("airport_potential", 0.) if has_traffic else 0.
        airport_pool = sum(x["pool"] for x in a.get("airport", {}).get("sources", [])) if has_traffic else 0.
        direct = destination*operating*factor + airport
        road = (through+visitor)*road_share*operating*factor + direct
        rings = capture(surface, appeal*ref["multiplier"]**options["transfer"])
        raw = capture(surface, appeal)
        for ring,baseline in zip(rings,raw):
            home = ring["bev"]*per_car/kwh*factor
            local = home*ring["share"]*operating
            ring.update(resident_visits=home, resident_energy=home*kwh,
                        resident_captured=local, raw_captured=home*baseline["share"]*operating,
                        market_visits=home+(through+visitor+destination+airport_pool)*factor,
                        station_visits=min(local+road,capacity))
        # Road flow at the pin belongs to both cumulative disks exactly once.
        local = rings[-1]["resident_captured"]
        day_types = row.get("day_types") or {"average":dict(days=365,factor=1.)}
        periods = {}
        for name,day in day_types.items():
            other = (through+visitor*day["factor"])*road_share*operating*factor + direct
            periods[name] = dict(days=day["days"],visits=min(local+other,capacity))
        visits = sum(v["days"]*v["visits"] for v in periods.values())/sum(v["days"] for v in periods.values())
        for ring in rings:
            ring["station_visits"] = sum(
                min(capacity, ring["resident_captured"] + direct + (through + visitor*d["factor"])*road_share*operating*factor)
                * d["days"] for d in day_types.values()) / sum(d["days"] for d in day_types.values())
        # Reconcile the disjoint pre-choice pools to delivered visits. Do not
        # apply the grid's net opportunity penalty to either component.
        gross = rings[-1]["market_visits"]
        selected = rings[-1]["resident_visits"]*rings[-1]["share"] + ((through+visitor)*road_share+destination)*factor
        if operating:
            selected += airport / operating
        accounting = dict(gross=gross, after_choice=selected,
                          after_opening=local+road, served=visits)
        row["market"] = dict(accounting=accounting, rings=rings,
                             population_bev=base_bev, origin_mix_used=use_mix, through_bev_share=fleet,
                             destination_visits=destination*factor, through_visits=through*factor, visitor_visits=visitor*factor,
                             station_visits=visits, energy=visits*kwh, day_types=periods,
                             resident_captured=local, road_captured=road-direct,
                             zero_through=min(capacity,local+direct+visitor*road_share*operating*factor),
                             all_through=min(capacity,local+direct+(traffic+visitor)*road_share*operating*factor),
                             no_transfer=min(capacity,rings[-1]["raw_captured"]+road),
                             wait_minutes=queue(station,kwh,local+road),
                             minimum_spec=sizing(station,kwh,local+road) if local+road else None)
        if airport:
            without = sum(day["days"]*min(capacity, local+direct-airport+
                          (through+visitor*day["factor"])*road_share*operating*factor)
                          for day in day_types.values()) / sum(d["days"] for d in day_types.values())
            row["market"].update(airport_increment=max(0., visits-without), airport_pool=airport_pool*factor)
        routes = a.get("rival_routes")
        if has_traffic and not a.get("road_groups"):
            # Preserve the original sources first. Airport energy uses only spare capacity.
            total_days = sum(day["days"] for day in day_types.values())
            served = np.zeros(4)
            for day in day_types.values():
                sources = np.array([local, through*road_share*operating*factor,
                                    visitor*day["factor"]*road_share*operating*factor, direct-airport])
                if sources.sum():
                    served += sources*min(1.,capacity/sources.sum())*day["days"]/total_days
            row["market"]["served_sources"] = dict(zip(
                ("resident", "through", "visitor", "destination"), served.tolist()))
            row["market"]["served_sources"]["airport"] = row["market"].get("airport_increment", 0.)
            row["market"]["capacity_per_day"] = capacity
            from .venue_sessions import session_mix
            row["market"]["session_mix"] = session_mix(
                options, lat, lon, served.tolist(), members/destination if destination else 0.)
            if airport:
                mix_row = row["market"]["session_mix"]
                mix_row["casual"] += row["market"]["airport_increment"]
                mix_row["total"] = visits
            row["market"]["destination_served"] = float(served[3])
            if (not airport and reference is None and routes and not destination and station.operating_hours == 24
                    and kwh == 35 and case["market_multiplier"] == 1):
                # Match the cold-start baseline, including daily seasonal caps.
                raw_local = rings[-1]["raw_captured"]
                cold = sum(day["days"]*min(capacity,raw_local+
                           (through+visitor*day["factor"])*road_share*operating)
                           for day in day_types.values())/total_days
                row["market"]["cold_panel"] = panel_comparison(cold,station.total_site_kw,capacity)
            if not routes:
                continue
            row["market"]["diversion"] = diversion(
                lat, lon, surface, values["kernel_radius_km"], values["outside_option_weight"],
                appeal*ref["multiplier"]**options["transfer"], served[:3].tolist(),
                a["competitors"], a["competition"])
    result["market_basis"] = dict(calibration=ref, includes_traffic=has_traffic,
                                  resident_kwh_per_car=per_car, **options)
    return result
