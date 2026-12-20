"""Phase 6.2: pre-competition charging occasions, independent of report exports."""
from decimal import Decimal, ROUND_HALF_UP

from .intercity import CORRIDOR_CAPTURE, STOP_COUNTERS, _counter
from .location import LocationDemandModel
from .site_profile import AREAS, recommend

# Mutually exclusive trip-purpose priors, not measured shares.
# Destination first (including residents), then local, then remaining through trips.
MIX = {
    "ตลาดสด": (50, 40, 10),
    "ปั๊มน้ำมัน": (10, 5, 85),
    "คาเฟ่และร้านอาหาร": (10, 40, 50),
    "จุดพักรถ": (5, 30, 65),
}
COUNTERS = {**STOP_COUNTERS, "shell_tha_pha_thoen": ("ลำปาง", 2568, 1, 1102, "617+097")}


def allocate(total, shares):
    """Largest remainders keep displayed hundredths additive."""
    if total < 0 or min(shares) < 0 or sum(shares) != 100:
        raise ValueError("invalid allocation")
    cents = int((Decimal(str(total))*100).to_integral_value(rounding=ROUND_HALF_UP))
    parts = [cents*w//100 for w in shares]
    order = sorted(range(len(parts)), key=lambda i: cents*shares[i] % 100, reverse=True)
    for i in order[:cents-sum(parts)]:
        parts[i] += 1
    return [n/100 for n in parts]


def preview(row, *, capture=CORRIDOR_CAPTURE):
    if not 0 <= capture <= 1:
        raise ValueError("invalid capture")
    if (row.get("eligibility_status") not in ("eligible", "low_relevance")
            or row.get("forecast_available") is False or row.get("scenario") != "base"
            or row.get("mode") != "urban"):
        return None
    matches = [poi for poi in row.get("top_pois", [])
               if poi.get("distance_km", 999) <= 0.05
               and f"{row['province']}/poi/{poi['poi_id']}" in AREAS]
    if len(matches) != 1:
        return None
    poi, = matches
    key = poi["poi_id"]
    profile = recommend(dict(id=f"{row['province']}/poi/{key}", name=poi["name"]), poi["category"])
    shares = MIX.get(profile["venue"])
    if not shares:
        return None
    old = row["gross_area_demand_sessions"]
    total = old
    inputs = dict(base=row["base_sessions"], spatial=row["spatial_boost_sessions"])
    if profile["area"] == "ระหว่างจังหวัด":
        counter = _counter(*COUNTERS[key]) if key in COUNTERS else None
        if not counter:
            return None
        direction = LocationDemandModel.DIRECTIONAL_FACTOR
        ev = row["fleet_ev_share_pct"]/100
        charge = LocationDemandModel.CHARGE_PROB["highway"]
        # Keep fractional sessions through the final step. No extra POI boost:
        # people coming for the venue already appear in the road traffic.
        total = counter["passenger_aadt"] * direction * ev * charge * capture
        inputs = dict(**counter, direction=direction, ev_share=ev, charge=charge, capture=capture)
    local, destination, through = allocate(total, shares)
    gross = round(local + destination + through, 2)
    return dict(profile=profile, year=row["year"], prior_pct=shares, inputs=inputs,
                before=old, after=gross, delta=round(gross-old, 2), local=local,
                destination=destination, through=through, stage="pre_competition_scenario")
