"""Reviewed roadside stops. A counter is a corridor proxy, never a site count."""
from functools import lru_cache

from .data import load_doh_aadt
from .location import LocationDemandModel

# Explicit links avoid assigning highway traffic to unrelated nearby venues.
STOP_COUNTERS = {
    "shell_mitre_chomphu": ("ลำปาง", 2568, 1, 1104, "697+942"),
    "mae_kachan_hot_spring": ("เชียงราย", 2568, 118, 201, "53+200"),
    "phufahsai_cafe_mae_chedi_mai": ("เชียงราย", 2568, 118, 201, "53+200"),
}
STOP_RADIUS_KM = 0.75
CORRIDOR_CAPTURE = 0.20  # existing screening assumption, not measured utilization


@lru_cache(maxsize=32)
def _counter(province, year, route, section, km):
    rows = load_doh_aadt(year, province)
    if rows.empty:
        return None
    match = rows[(rows.iloc[:, 0] == route) & (rows.iloc[:, 1] == section)
                 & (rows.iloc[:, 3].astype(str).str.strip() == km)]
    if len(match) != 1:
        return None
    row = match.iloc[0]
    passenger = int(row.iloc[4]) + int(row.iloc[5])
    total = int(row.iloc[14])
    if not 0 < passenger <= total:
        return None
    return dict(route=route, section=section, km=km, year_be=year,
                total_aadt=total, passenger_aadt=passenger)


def stop_traffic(province, contributions):
    canonical = {"chiang rai": "เชียงราย", "lampang": "ลำปาง"}.get(province.strip().lower(), province.strip())
    if canonical not in {"เชียงราย", "ลำปาง"}:
        return None
    for item in sorted(contributions, key=lambda p: p["distance_km"]):
        key = STOP_COUNTERS.get(item.get("poi_id"))
        if key and key[0] == canonical and item["distance_km"] <= STOP_RADIUS_KM:
            return _counter(*key)
    return None


def estimate_stop(model, lat, lon, year, traffic):
    # Exclude trucks and buses. Assume one accessible direction until surveyed.
    share = LocationDemandModel.DIRECTIONAL_FACTOR
    estimate = model.estimate(lat, lon, year, location_type="highway",
                              aadt=round(traffic["passenger_aadt"] * share))
    estimate["aadt_source"] = "doh_passenger_direction:{year_be}:{route}:{km}".format(**traffic)
    estimate["corridor"] = dict(traffic, direction_share=share, capture_share=CORRIDOR_CAPTURE)
    return estimate
