"""Optional directed road distances for reference map pins, with no live routing."""
import json
from functools import lru_cache
from math import exp
from pathlib import Path

from .competition import distance_km


@lru_cache(maxsize=1)
def snapshot():
    return json.loads((Path(__file__).resolve().parents[1] / "data/phayao_dc_driving.json").read_text("utf8"))


def route_pressure(province, lat, lon, rivals, candidates, radius, mode):
    anchor = None
    if province.strip().lower() in {"phayao", "พะเยา"}:
        anchor = next((a for a in snapshot()["anchors"].values()
                       if distance_km(lat, lon, *a["point"]) <= .05), None)
    points = {r.get("station_id") or r.get("name"): r for r in rivals}
    matched = 0
    for c in candidates:
        c["scenario_pressure"] = c["pressure"]
        key = c["station_id"]
        route = anchor and anchor["routes"].get(key)
        if not route or key not in points:
            continue
        r = points[key]
        if distance_km(float(r["lat"]), float(r["lon"]), *route["point"]) > .025:
            continue
        matched += 1
        c["drive"] = route
        if mode == "straight":
            continue
        # Same Gaussian kernel. Split equally between directions in balanced mode.
        # Clamp to the radial distance to avoid extra pressure from road snapping.
        def factor(metres):
            direct = c["distance_km"]
            road = max(direct, metres / 1000.)
            return exp((direct**2 - road**2) / radius**2)
        out, back = factor(route["out_m"]), factor(route["back_m"])
        c["scenario_pressure"] *= {"outbound": out, "inbound": back,
                                   "balanced": (out + back) / 2, "auto": (out + back) / 2}[mode]
    if mode == "auto":
        mode = "balanced" if matched and matched == len(candidates) else "straight"
        if mode == "straight":
            for c in candidates:
                c["scenario_pressure"] = c["pressure"]
    if mode != "straight" and not matched:
        raise ValueError("No matching DC driving routes for this pin")
    if matched:
        return dict(mode=mode, matched=matched, fallback=len(candidates)-matched,
                    anchor=anchor["point"], retrieved=snapshot()["retrieved_bangkok"])
    return None
