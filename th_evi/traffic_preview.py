"""Conditional DC visits for mapped roads without observed transfer stations."""
from dataclasses import replace
from math import sqrt

from .rival_routes import route_pressure
from .site_fleet import site_fleet
from .competition import dc_competition_pressure
from .location import LocationDemandModel
from .phayao_traffic import coop_proxy


def queue(station, kwh, arrivals):
    """M/M/c with equal power sharing at full occupancy and uniform arrivals."""
    c = station.guns
    kw = min(station.mean_active_kw, station.total_site_kw / c)
    duration = (kwh / kw + station.plug_overhead_minutes / 60) / station.availability
    load = arrivals * duration / station.operating_hours
    utilization = load / c
    if utilization >= 1:
        return None
    # Erlang B recurrence followed by conversion to Erlang C.
    blocking = 1.
    for i in range(1, c + 1):
        blocking = load * blocking / (i + load * blocking)
    delayed = blocking / (1 - utilization + utilization * blocking)
    return delayed * duration * 60 / (c - load)


def sizing(station, kwh, visits):
    # Compare a single 30 kW outlet and dual-output cabinets at equal arrivals.
    choices = [(30, 1), (60, 2), (120, 2), (180, 2), (240, 4), (360, 6), (480, 8)]
    for power, bays in choices:
        alt = replace(station, total_site_kw=power, guns=bays,
                      max_kw_per_gun=min(power, 180), mean_active_kw=min(station.mean_active_kw, power))
        wait = queue(alt, kwh, visits)
        if wait is not None and wait <= 5:
            return dict(kw=power, bays=bays, wait_minutes=wait)
    return None


def traffic_preview(*, province, lat, lon, year, station, average_session_kwh,
                    kernel_radius_km, outside_option_weight, scenarios, public_access_assumed,
                    competitor_weights=None, rival_distance="straight", groups=None, direct=None, pin_traffic=None,
                    exclude_station=None, section_proxy=False, local_grid=False):
    from .spatial import load_competitors_for_province
    from .heatmap import generate_province_heatmap
    if not public_access_assumed:
        raise ValueError("Public access required")
    kwh = 30 if average_session_kwh is None else average_session_kwh
    if not 1 <= kwh <= 200:
        raise ValueError("Invalid energy")
    # A fixed reference grid for road context only. No heat score enters visits.
    proxy = province.lower() in {"phayao", "พะเยา"} and coop_proxy(lat, lon)
    if proxy:
        # DOH 2568 section 1301 at 836+967, passenger categories 1 and 2.
        flow, kind, source = 15385, "suburban", "doh_2568_passenger_1301"
    else:
        grid = generate_province_heatmap(province, year, "base", .5, "urban",
                                         **({"traffic_pin": (lat, lon)} if local_grid else {}))
        cell = next((p for p in grid["points"]
                     if abs(p["lat"] - lat) <= grid["lat_step_deg"]/2
                     and abs(p["lon"] - lon) <= grid["lon_step_deg"]/2), None)
        if not cell or not cell.get("aadt_used"):
            from .airport_demand import nearby
            if not any(nearby(lat, lon)):
                raise ValueError("Outside traffic support")
            cell = dict(aadt_used=0, location_type="destination", aadt_source="airport_only")
        flow, kind, source = cell["aadt_used"], cell["location_type"], cell["aadt_source"]
        if source.startswith("doh_2568_section_proxy"):
            # A nearby side street must not inherit the cooperative's flow.
            flow, source = LocationDemandModel(province)._aadt_with_source(lat, lon, kind)
    road = None
    if section_proxy and source == "location_type_default" and pin_traffic is None:
        from .traffic import passenger_section
        road = passenger_section(province, lat, lon)
        if road:
            flow = road["counter"]["passenger_aadt"]
            source = f'doh_passenger_section:{road["year_be"]}:{road["route"]}:{road["counter"]["km"]}'
    direction = 1 if source.startswith("doh_passenger_direction") else .5
    if pin_traffic is not None:
        original = dict(flow=flow, direction=direction, source=source)
        if pin_traffic["accessible"] > pin_traffic["total"]:
            raise ValueError("Accessible count exceeds total traffic")
        flow = pin_traffic["total"] / pin_traffic["full_days"]
        direction = pin_traffic["accessible"] / pin_traffic["total"]
        source = "user_pin_counts"
    fleet, fleet_source = site_fleet(year, province)
    probability = LocationDemandModel.CHARGE_PROB.get(kind, .05)
    if groups:
        from .site_segments import road_groups
        groups = road_groups(groups, fleet, probability)
        fleet = sum(g["share"] * g["bev_share"] for g in groups.values())
        rate = sum(g["contribution"] for g in groups.values())
        probability = rate / fleet if fleet else 0.
    pool = flow * direction * fleet * probability
    rivals = load_competitors_for_province(province, include_nationwide_kml=False)
    if exclude_station:
        rivals = [r for r in rivals if r.get("station_id") != exclude_station]
    pressure = dc_competition_pressure(lat, lon, rivals, kernel_radius_km)
    # Counterfactual weights affect only this pin, before share and capacity.
    weights = competitor_weights or {}
    candidates = []
    for item in pressure["contributions"]:
        if item["pressure"] <= 0:
            continue
        entry = {k: item[k] for k in ("station_id", "name", "network", "distance_km",
                  "pressure", "verification_status", "opening_hours", "access_scope",
                  "compatible_guns", "max_kw")}
        entry["weight"] = weights.get(entry["station_id"], 1.)
        candidates.append(entry)
    if (set(weights) - {c["station_id"] for c in candidates}
            or any(not 0 <= w <= 1 for w in weights.values())):
        raise ValueError("Invalid competitor or weight for this location")
    routes = route_pressure(province, lat, lon, rivals, candidates, kernel_radius_km, rival_distance)
    effective = sum(c["scenario_pressure"] * c["weight"] for c in candidates)
    # Apply the same shared-power convention as rival sites, but allow
    # partial occupancy: adding a socket cannot reduce the best configuration.
    appeal = max(min(station.max_kw_per_gun, station.total_site_kw / count)
                 / 120 * sqrt(count) for count in range(1, station.guns + 1))
    rows = []
    extra = 0.
    if direct is not None:
        net = direct["attempts_per_day"] - direct["already_in_road_or_tourism"]
        extra = net * station.availability * station.demand_in_open_hours_share
    for case in scenarios:
        weight = appeal * case["relative_access_attractiveness"]
        share = weight / (outside_option_weight + effective + weight)
        demand = (pool * share * station.availability * station.demand_in_open_hours_share
                  * case["market_multiplier"])
        capacity = station.connector_capacity(kwh) / kwh
        demand += extra
        visits = min(demand, capacity)
        rows.append(dict(name=case["name"], estimated_charging_visits_per_day=visits,
                         potential_charging_visits_per_day=demand,
                         site_served_connector_kwh_per_day=visits*kwh,
                         capacity_limited=demand > capacity, choice_share=share))
    result = dict(method="traffic_scenario", estimate_available=True, forecast_available=False,
                assumptions=dict(average_session_kwh=kwh, flow=flow, source=source,
                                 direction=direction, fleet_share=fleet, fleet_source=fleet_source, probability=probability,
                                 pool=pool, competition=effective, competitors=candidates, rival_routes=routes,
                                 baseline_competition=pressure["pressure"]),
                missing_competitor_evidence=pressure["unknown_station_ids"], scenarios=rows)
    if road:
        result["assumptions"]["road_section"] = road
    if pin_traffic is not None:
        result["assumptions"].update(pin_traffic=pin_traffic, original_traffic=original)
    if direct is not None:
        result["assumptions"]["direct_visits"] = dict(
            **direct, incremental_attempts=net, potential_per_day=extra,
            source="user_scenario", overlap_verified=False)
        for row in rows:
            row["nonvisitor_potential"] = row["potential_charging_visits_per_day"]
    if groups:
        result["assumptions"]["road_groups"] = groups
    return result


def with_wait(result, station):
    kwh = result["assumptions"]["average_session_kwh"]
    for row in result["scenarios"]:
        arrivals = row["potential_charging_visits_per_day"]
        row["wait_minutes"] = queue(station, kwh, arrivals)
        row["minimum_spec"] = sizing(station, kwh, arrivals) if arrivals else None
    return result
