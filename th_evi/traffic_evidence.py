"""Input provenance and volume stress tests, not a fitted prediction interval."""
from copy import deepcopy

from .tourism import apply_mix


def mix_with_evidence(result, values, options, groups):
    a = result["assumptions"]
    source = a["source"]
    pin = source == "user_pin_counts"
    level = "pin_input" if pin else ("default" if source == "location_type_default" else "road_proxy")
    if source == "user_window_estimate":
        level = "window_estimate"
    evidence = dict(traffic_basis=level, traffic_source=source,
                    direction_basis="pin_input" if pin or level == "window_estimate" else
                    ("directional_proxy" if source.startswith("doh_passenger_direction") else "assumed_half"),
                    fleet_basis=a["fleet_source"],
                    bev_overrides=[k for k,g in (groups or {}).items() if g["bev_share"] is not None],
                    charging_basis="assumptions", station_validation="unverified",
                    missing_competitors=len(result.get("missing_competitor_evidence") or []),
                    flow_factors=[.75,1.,1.25], volume_sensitivity=[])
    # Recompute overlap, seasonal weights and shared capacity at each endpoint.
    station = values["station"]
    kwh = a["average_session_kwh"]
    cap = station.connector_capacity(kwh)/kwh
    extra = a.get("direct_visits", {}).get("potential_per_day",0.)
    for factor in (.75,1.25):
        trial = deepcopy(result)
        params = trial["assumptions"]
        params["flow"] *= factor
        params["pool"] *= factor
        for row in trial["scenarios"]:
            demand = max(0.,row["potential_charging_visits_per_day"]-extra)*factor+extra
            row["estimated_charging_visits_per_day"] = min(cap,demand)
        trial = apply_mix(trial,values,options)
        evidence["volume_sensitivity"].append(
            [row["estimated_charging_visits_per_day"] for row in trial["scenarios"]])
    result = apply_mix(result, values, options)
    low,high = evidence["volume_sensitivity"]
    evidence["volume_sensitivity"] = [
        dict(name=row["name"],low=lo,base=row["estimated_charging_visits_per_day"],high=hi)
        for row,lo,hi in zip(result["scenarios"],low,high)]
    from .paired_reference import scenario
    comparison = scenario(values, result)
    if comparison is not None:
        evidence["paired_reference"] = comparison
    result["evidence"] = evidence
    return result
