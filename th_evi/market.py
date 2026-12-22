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


PILOT_AREAS = {"เชียงใหม่":"chiang_mai", "พะเยา":"phayao"}


def activity_weights(xs, ys, areas):
    """Strongest urban catchment only, tapering to zero at its boundary."""
    score = np.zeros(len(xs))
    for area in areas:
        if area["area_type"] != "urban_fringe":
            continue
        lat, lon, radius = (float(area[k]) for k in ("center_lat","center_lon","radius_km"))
        if not (radius > 0 and all(map(isfinite,(lat,lon,radius)))):
            raise ValueError("Invalid business area")
        distance = np.hypot((xs-lon)*111.195*cos(radians(lat)),(ys-lat)*111.195)
        score = np.maximum(score, 1-(distance/radius)**2)
    return 1 + .5*score


@lru_cache(maxsize=2)
def activity_grid(name):
    """Normalize over the province before slicing any 5/10 km market."""
    x,y,zones,raw,factors,labels = grid()
    code = labels.tolist().index(name)
    iy,ix = np.nonzero((zones==code) & (raw>0))
    base = raw[iy,ix].astype(float)*factors[code,2]
    weights = activity_weights(x[ix], y[iy], read(f"business_areas_{PILOT_AREAS[name]}.csv"))
    normalizer = np.average(weights,weights=base) if base.sum() else 1.
    return code, normalizer


def population(lat, lon, activity=False):
    x, y, zones, raw, factors, labels = grid()
    scale = 111.195 * cos(radians(lat))
    iy, ix = np.nonzero((np.hypot((x-lon)*scale, (y[:,None]-lat)*111.195) <= 10) & (raw>0))
    code = zones[iy,ix]
    quantities = raw[iy,ix,None] * factors[code]
    provinces = sorted(set(labels[code].tolist()))
    if activity:
        for name in provinces:
            if name in PILOT_AREAS:
                key, norm = activity_grid(name)
                selected = code==key
                weights = activity_weights(x[ix[selected]], y[iy[selected]],
                                           read(f"business_areas_{PILOT_AREAS[name]}.csv"))
                quantities[selected,2] *= weights/norm
    return x[ix], y[iy], quantities, provinces


def utility(kw, guns):
    return kw / 120 * sqrt(guns)


def inventory(lat, lon, provinces, exclude=None, weights=None):
    weights = weights or {}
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
            if any(n==e["network"] and distance_km(a,b,i,j)<.06 for i,j,n,_,_ in sites):
                continue
            strength = utility(e["pressure_kw_per_head"], e["compatible_guns"] or 1)
            # Preserve the physical inventory (including zero-weight sites) for deduplication.
            sites.append((a,b,e["network"],d,strength * weights.get(e["station_id"], 1.)))
    return sites


def field(lat, lon, radius=3., outside=1., exclude=None, activity=False, weights=None):
    x,y,quantities,provinces = population(lat,lon,activity)

    scale = 111.195*cos(radians(lat))
    def km(a,b):
        return np.hypot((x-b)*scale,(y-a)*111.195)
    distance = km(lat,lon)
    sites = inventory(lat,lon,provinces,exclude,weights)
    other = np.full(len(x),float(outside))
    for a,b,_,_,strength in sites:
        other += strength*np.exp(-(km(a,b)/radius)**2)
    return distance, quantities, sites, np.exp(-(distance/radius)**2)/other, outside/other


def capture(surface, appeal, *, allocation=False):
    distance, quantities, sites, odds, outside_fraction = surface
    candidate = appeal*odds
    probability = candidate/(candidate+1)
    rings=[]
    for limit in (5,10):
        mask=distance<=limit
        people, homes, cars = quantities[mask].sum(axis=0)
        reach = float(np.dot(quantities[mask,2],probability[mask]))
        # Among residents who do not select this station, split the remaining
        # probability using the same rival and outside weights as field().
        rings.append(dict(radius=limit,population=round(people),households=round(homes),
                          bev=float(cars), rivals=sum(int(s[3]<=limit) for s in sites),
                          effective_bev=reach, share=reach/float(cars) if cars else 0.))
        if allocation:
            rival = float(np.dot(quantities[mask,2], (1-probability[mask])*(1-outside_fraction[mask])))
            rings[-1]["rival_share"] = rival/float(cars) if cars else 0.
    return rings


def fit_choice(surface, ref_power, orders, energy):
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


@lru_cache(maxsize=2)
def calibration(activity=False):
    from datetime import date, timedelta
    import json
    from .site_demand import reference_evidence
    observed = json.loads((DATA/"meta_mall_market_counts.json").read_text())
    dates = [str(date(2026,11,13)+timedelta(days=i)) for i in range(35)]
    counts = [observed[k] for k in dates]
    train, test = sum(counts[:21])/21, sum(counts[21:])/14
    energy = reference_evidence("เชียงใหม่")[2]["mean_connector_kwh_per_order"]
    # Fit one choice coefficient to aggregate daily energy, not individual vehicles.
    surface = field(*META, exclude=META_ID, activity=activity)
    ref_power = utility(720/6,6)
    def solve(orders):
        return fit_choice(surface, ref_power, orders, energy)
    train_factor = solve(train)
    prediction = capture(surface, ref_power*train_factor)[1]["effective_bev"] * 1.75 / energy
    from .market_validation import errors
    return dict(daily_holdout=errors(counts[21:], [prediction]*14),
                rivals_5km=sum(int(s[3] <= 5) for s in surface[2]),
                rivals_10km=sum(int(s[3] <= 10) for s in surface[2]),
                orders=sum(counts), days=len(counts), mean_orders=sum(counts)/35,
                observed_kwh_per_order=energy, train_factor=train_factor,
                holdout_actual=test, holdout_prediction=prediction,
                holdout_error_pct=100*(prediction-test)/test if test else None,
                multiplier=solve(sum(counts)/len(counts)))


def serve_periods(local, through, visitor, capacity, calendar, *, weekday_through=None):
    """Share capacity per calendar cell before averaging across months."""
    totals = dict(resident=0., through=0., visitor=0.)
    periods = {}
    days = sum(d["days"] for d in calendar.values())
    for key, day in calendar.items():
        label = key[1] if isinstance(key,tuple) else key
        road = weekday_through if label == "weekday" and weekday_through is not None else through
        incoming = dict(resident=local, through=road, visitor=visitor*day["factor"])
        total = sum(incoming.values())
        fraction = min(1., capacity/total) if total else 0.
        for k, amount in incoming.items():
            totals[k] += amount*fraction*day["days"]/days
        group = periods.setdefault(label,dict(days=0, visits=0.))
        group["days"] += day["days"]
        group["visits"] += min(capacity,total)*day["days"]
    for group in periods.values():
        group["visits"] /= group["days"]
    return sum(totals.values()), totals, periods


def daytime_trial(config, cars, through, visitor, ring, factor, scale, capacity, calendar):
    """Replace a subset of nonlocal trips on working days only."""
    share = config["weekday_share"]
    trips = cars * share
    removed = through * share
    added = trips * config["bev_share"] * config["charge_probability"]
    visits, _, periods = serve_periods(
        ring["resident_captured"], through*scale, visitor*scale, capacity, calendar,
        weekday_through=(through-removed+added)*scale)
    weekdays = periods.get("weekday", {}).get("days", 0)
    weight = weekdays / sum(p["days"] for p in periods.values())
    return dict(weekday_trips=trips, weekdays=weekdays,
                replaced_visits=removed*factor*weight, daytime_visits=added*factor*weight,
                market_visits=ring["market_visits"]+(added-removed)*factor*weight,
                station_visits=visits, day_types=periods, validated=False)


def destination_trial(config, station, kwh, factor, local, road, visitor, capacity, calendar):
    """Full-target DC sessions from one venue, using only spare bay time and energy."""
    cars = config["arrivals"] * config["car_share"] / config["persons_per_car"]
    bev = cars * config["bev_share"]
    attempts = bev * config["charge_probability"] * config["capture"] * factor
    duplicate = attempts * config["overlap"]
    eligible = (attempts - duplicate) * station.demand_in_open_hours_share * station.availability
    dwell = min(config["dwell_minutes"], 60 * station.operating_hours)
    kw = min(station.mean_active_kw, station.total_site_kw / station.guns)
    energy = min(kwh, kw * max(0., dwell - station.plug_overhead_minutes) / 60)
    hours = station.operating_hours * station.availability
    base_minutes = 60 * kwh / station.mean_active_kw + station.plug_overhead_minutes
    days = sum(day["days"] for day in calendar.values())
    extra = 0.
    if energy >= kwh:
        for day in calendar.values():
            base = min(capacity, local + road + visitor * day["factor"])
            # Assume cars remain in the bay for the entire stop, even after charging.
            free_minutes = max(0., hours * 60 * station.guns - base * base_minutes)
            free_energy = max(0., hours * station.total_site_kw - base * kwh)
            extra += min(eligible, free_minutes / dwell, free_energy / kwh) * day["days"] / days
    return dict(cars=cars, bev=bev, attempts=attempts, duplicate=duplicate,
                eligible=eligible, available_kwh=energy, reaches_target=energy >= kwh,
                extra_visits=extra, extra_kwh=extra*kwh, validated=False)


def market_allocation(ring, road_pool, road_share, pressure, outside, operating):
    """Allocate choice before service losses. Rival choices are not observed sales."""
    home = ring["resident_visits"]
    selected = home*ring["share"] + road_pool*road_share
    rivals = home*ring["rival_share"] + road_pool*(1-road_share)*pressure/(pressure+outside)
    return dict(rivals=rivals, outside=max(0., ring["market_visits"]-selected-rivals),
                selected=selected, unavailable=selected*(1-operating),
                capacity_loss=max(0., selected*operating-ring["station_visits"]),
                served=ring["station_visits"])


def market_preview(result, values, options, tourism):
    """Attach an independent market scenario. Do not sum the nested disks."""
    from .traffic_preview import queue, sizing
    lat,lon = values["lat"],values["lon"]
    station = values["station"]
    kwh = result["assumptions"]["average_session_kwh"]
    ref = calibration()
    # Access and shared power affect residents too. Pin-to-rival road distances
    # do not describe routes from each resident grid cell.
    weights = {r["station_id"]: r["weight"] for r in result["assumptions"].get("competitors", [])
               if r.get("weight", 1.) != 1.}
    surface = field(lat, lon, values["kernel_radius_km"], values["outside_option_weight"],
                    META_ID if distance_km(lat,lon,*META)<.075 else None, weights=weights)
    if not len(surface[0]):
        return result
    from .constants import canonical_province_name
    compare = canonical_province_name(values["province"]) in PILOT_AREAS
    if compare:
        # Same grid, rivals and odds as baseline. Only resident allocation changes.
        trial_surface = (surface[0], population(lat,lon,True)[2], *surface[2:])
        trial_ref = calibration(True)
    per_car = options["daily_km"]*.18*options["public_dc_share"]/.90
    strength = utility(min(station.max_kw_per_gun,station.total_site_kw/station.guns),station.guns)
    has_traffic = result["method"] == "traffic_scenario"
    a = result["assumptions"]
    mix = a.get("tourism") or {}
    segmented = options.get("transit_only", False)
    if segmented and not a.get("road_groups"):
        raise ValueError("Transit-only market requires traffic road groups")
    capacity = station.connector_capacity(kwh)/kwh
    destination = options.get("destination")
    if destination and (not has_traffic or a.get("road_groups")):
        raise ValueError("Destination comparison requires an unsegmented traffic market")
    daytime = options.get("daytime") if has_traffic else None
    if daytime:
        from .visitor_travel import day_types as calendar_types
        # The aggregate mode assumes equal trip and demand shares before replacement.
        nonlocal_flow = (a["road_groups"]["transit"]["cars_per_day"] if segmented else
                         mix.get("remaining_road_cars", a["flow"]) * options["through_share"])
        accessible = nonlocal_flow * a["direction"]
        calendar = calendar_types(values["year"], tourism, monthly=bool(mix.get("month_weights")))
    for row,case in zip(result["scenarios"], values["scenarios"]):
        appeal = strength*case["relative_access_attractiveness"]
        operating = station.availability*station.demand_in_open_hours_share
        factor = case["market_multiplier"]
        visitor = mix.get("visitor_pool",0.) if has_traffic else 0.
        traffic = max(0.,a["pool"]-visitor) if has_traffic else 0.
        road_share = row.get("choice_share",0.)
        through = (a["road_groups"]["transit"]["pool"] if segmented
                   else traffic*options["through_share"])
        road = (through+visitor)*road_share*operating*factor
        rings = capture(surface, appeal*ref["multiplier"]**options["transfer"], allocation=has_traffic)
        raw = capture(surface, appeal)
        for ring,baseline in zip(rings,raw):
            home = ring["bev"]*per_car/kwh*factor
            local = home*ring["share"]*operating
            ring.update(resident_visits=home, resident_energy=home*kwh,
                        resident_captured=local, raw_captured=home*baseline["share"]*operating,
                        market_visits=home+(through+visitor)*factor,
                        station_visits=min(local+road,capacity))
        # Road flow at the pin belongs to both cumulative disks exactly once.
        local = rings[-1]["resident_captured"]
        day_types = row.get("day_types") or {"average":dict(days=365,factor=1.)}
        if mix.get("month_weights"):
            from .visitor_travel import day_types as calendar_types
            day_types = calendar_types(values["year"],mix,monthly=True)
        scale = road_share*operating*factor

        def serve(residents, passing):
            return serve_periods(residents, passing*scale, visitor*scale, capacity, day_types)

        for ring in rings:
            visits, served, periods = serve(ring["resident_captured"], through)
            ring.update(station_visits=visits, served=served,
                        station_fraction=visits/ring["market_visits"] if ring["market_visits"] else None)
        # Rings are cumulative. Only the outer disk drives the headline.
        visits = rings[-1]["station_visits"]
        row["market"] = dict(rings=rings, through_visits=through*factor, visitor_visits=visitor*factor,
                             station_visits=visits, energy=visits*kwh, day_types=periods,
                             resident_captured=local, road_captured=road,
                             zero_through=serve(local,0.)[0],
                             all_through=serve(local,traffic)[0],
                             no_transfer=serve(rings[-1]["raw_captured"],through)[0],
                             wait_minutes=queue(station,kwh,local+road),
                             minimum_spec=sizing(station,kwh,local+road) if local+road else None)
        if has_traffic:
            row["market"]["allocation"] = market_allocation(
                rings[-1], (through+visitor)*factor, road_share, a["competition"],
                values["outside_option_weight"], operating)
        if compare:
            sensitivity = []
            for weight in (0., .5, 1.):
                choice = capture(surface, appeal*ref["multiplier"]**weight)[-1]["share"]
                net = serve(rings[-1]["resident_visits"]*choice*operating, through)[0]
                sensitivity.append(net)
            row["market"]["transfer_sensitivity"] = sensitivity
        if destination:
            trial = destination_trial(destination, station, kwh, factor, local, through*scale,
                                      visitor*scale, capacity, day_types)
            row["market"]["destination_comparison"] = dict(
                trial, station_visits=visits+trial["extra_visits"])
        if daytime:
            row["market"]["daytime_comparison"] = daytime_trial(
                daytime, accessible, through, visitor, rings[-1], factor, scale, capacity, calendar)
        if compare:
            alt = capture(trial_surface,appeal*trial_ref["multiplier"]**options["transfer"])[-1]
            home = alt["bev"]*per_car/kwh*factor
            net = serve(home*alt["share"]*operating,through)[0]
            row["market"]["activity_comparison"] = dict(
                bev=alt["bev"],market_visits=home+(through+visitor)*factor,
                station_visits=net,validated=False)
    result["market_basis"] = dict(calibration=ref, includes_traffic=has_traffic,
                                  resident_kwh_per_car=per_car, **options)
    if compare:
        from .market_validation import cross_site
        result["market_basis"]["cross_site"] = cross_site()
    return result
