"""Conditional, mutually exclusive trip groups in the traffic station preview."""
from math import fsum

ROAD = ("local", "transit", "commercial")


def road_groups(config, fleet, probability):
    groups = {}
    for key in ROAD:
        item = config[key]
        ev = fleet if item["bev_share"] is None else item["bev_share"]
        charge = probability if item["charge_probability"] is None else item["charge_probability"]
        groups[key] = dict(share=item["share"], bev_share=ev, charge_probability=charge,
                           contribution=item["share"] * ev * charge)
    if abs(fsum(x["share"] for x in groups.values()) - 1) > 1e-9:
        raise ValueError("Road shares must sum to 100%")
    return groups


def split_served(result, options):
    """Allocate only served sessions, after day-specific capacity and competition."""
    a = result["assumptions"]
    groups = a.get("road_groups")
    if not groups:
        return result
    mix = a.get("tourism", {})
    flow = mix.get("remaining_road_cars", a["flow"])
    total = fsum(g["contribution"] for g in groups.values())
    for group in groups.values():
        group["cars_per_day"] = flow * group["share"]
        group["pool"] = flow * a["direction"] * group["contribution"]
    night = options["overnight_share"]
    if mix.get("model_return"):
        night = mix["overnight_charge_contribution"] / mix["charge_rate"] if mix["charge_rate"] else 0.
    for row in result["scenarios"]:
        served = row["estimated_charging_visits_per_day"]
        visitors = min(served, row.get("tourist_visits", 0.))
        airport = min(row.get("airport_increment", 0.), max(0., served-visitors))
        road = served - visitors - airport
        # Both nonvisitor streams are constant across periods. Proportional
        # capacity allocation preserves their ratio even on festival days.
        if "direct_visits" in a:
            base = row["nonvisitor_potential"]
            fraction = a["direct_visits"]["potential_per_day"] / base if base else 0.
            direct_served = road * fraction
            road -= direct_served
        sessions = {k: road * g["contribution"] / total if total else 0. for k, g in groups.items()}
        if airport:
            sessions["airport"] = airport
        sessions.update(day_trip=visitors * (1-night), overnight=visitors * night)
        if "direct_visits" in a:
            sessions["direct"] = direct_served
        row["served_segments"] = {
            k: dict(sessions=v, kwh=v*a["average_session_kwh"]) for k, v in sessions.items()
        }
    return result
