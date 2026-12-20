"""Mix conditional choices before station capture. Aggregate calendar cells after capacity."""
from .return_trip import return_trip
from .visitor_travel import travel


def journey_mix(province, values, options):
    profiles = options.get("trip_profiles") or [{"weight": 1.}]
    total = sum(p["weight"] for p in profiles)
    parts = []
    for profile in profiles:
        params = {**options, **profile}
        result = travel(province, values["lat"], values["lon"], params, values["year"])
        if options.get("model_return"):
            return_trip(result, params, values["station"])
        parts.append((profile["weight"] / total, result))
    if not options.get("trip_profiles"):
        return parts[0][1]

    # All profiles have identical origin ordering, fleet and access assumptions.
    combined = dict(parts[0][1])
    fields = ["arrival_soc", "charge_rate", "enroute_stops"]
    origin_fields = ["arrival_soc", "probability", "enroute_stops"]
    if options.get("model_return"):
        fields += ["arrival_charge_rate", "return_shortfall_share",
                   "day_charge_contribution", "overnight_charge_contribution"]
        origin_fields += ["return_leg_km", "return_gap_kwh"]
    for key in fields:
        combined[key] = sum(w * r[key] for w, r in parts)
    combined["profile_results"] = [
        dict(share=w, **{key: r[key] for key in fields}) for w, r in parts]
    combined["origins"] = [
        {**rows[0], **{key: sum(w * row[key] for (w, _), row in zip(parts, rows))
                       for key in origin_fields}}
        for rows in zip(*(r["origins"] for _, r in parts))]
    return combined


def group_daily(cells, axis):
    groups = {}
    for key, cell in cells.items():
        group = groups.setdefault(key[axis], {"days": 0})
        group["days"] += cell["days"]
        for metric, value in cell.items():
            if metric != "days":
                group[metric] = group.get(metric, 0.) + value * cell["days"]
    for group in groups.values():
        for metric in group:
            if metric != "days":
                group[metric] /= group["days"]
    return groups
