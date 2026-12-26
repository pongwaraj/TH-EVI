"""Offline Chiang Mai traffic evidence. Road context is never measured site access."""
from collections import defaultdict
from functools import lru_cache
import json
from math import atan2, cos, degrees, floor, hypot, radians
from pathlib import Path


FILE = Path(__file__).resolve().parents[1] / "data/chiang_mai_traffic_2568.json"
MAX_ALONG_KM = 3.0
GRID_RADIUS_M = 500
PIN_RADIUS_M = 75
AMBIGUITY_M = 75
METHOD = "cm_section_chainage_v1"


@lru_cache(maxsize=1)
def inventory():
    data = json.loads(FILE.read_text(encoding="utf8"))
    # Override geometry only. Keep all official 2568 counts and section keys.
    local = json.loads(FILE.with_name("san_sai_roads.json").read_text(encoding="utf8"))
    by_section = {(r["route"], r["name"]): r for r in data["roads"]}
    for row in local["roads"]:
        by_section[row["route"], row["name"]]["tracks"] = row["tracks"]
    return data


def counter_on_track(road, track, km):
    # Do not extrapolate across gaps, junctions or another control section.
    candidates = [c for c in road["counters"] if track[0][0] <= c["chainage"] <= track[-1][0]
                  and abs(c["chainage"] - km) < MAX_ALONG_KM]
    return min(candidates, key=lambda c: abs(c["chainage"] - km), default=None)


def counter_locations():
    """Interpolated positions for inspection, separate from official survey coordinates."""
    for road in inventory()["roads"]:
        for c in road["counters"]:
            for track in road["tracks"]:
                for a, b in zip(track, track[1:]):
                    if a[0] <= c["chainage"] <= b[0]:
                        t = (c["chainage"] - a[0]) / (b[0] - a[0])
                        yield dict(route=road["route"], **c,
                                   lat=round(a[1]+t*(b[1]-a[1]), 5), lon=round(a[2]+t*(b[2]-a[2]), 5),
                                   bracket_km=[a[0], b[0]], status="interpolated_not_survey_gps")
                        break


@lru_cache(maxsize=1)
def _index():
    # Each 0.01 degree bin contains nearby segments including a 500 m search halo.
    bins = defaultdict(list)
    for road in inventory()["roads"]:
        for track in road["tracks"]:
            for a, b in zip(track, track[1:]):
                def covered(i):
                    return range(floor(min(a[i], b[i])*100)-1, floor(max(a[i], b[i])*100)+2)
                for y in covered(1):
                    for x in covered(2):
                        bins[y, x].append((road, track, a, b))
    return dict(bins)


def _project(lat, lon, a, b):
    scale = 111195 * cos(radians(lat))
    x, y = (lon-a[2])*scale, (lat-a[1])*111195
    dx, dy = (b[2]-a[2])*scale, (b[1]-a[1])*111195
    t = max(0, min(1, (x*dx+y*dy)/(dx*dx+dy*dy)))
    return hypot(x-t*dx, y-t*dy), a[0]+t*(b[0]-a[0]), degrees(atan2(dx, dy)) % 360


def road_context(lat, lon):
    """Nearest projected road, with a conservative veto at competing alignments."""
    best = {}
    for road, track, a, b in _index().get((floor(lat*100), floor(lon*100)), ()):
        distance, km, bearing = _project(lat, lon, a, b)
        if distance > GRID_RADIUS_M:
            continue
        key = (road["route"], road["name"])
        if key not in best or best[key][0] > distance:
            best[key] = distance, km, bearing, road, track
    if not best:
        return {"status": "no_alignment", "weight": 0.0}
    matches = sorted(best.values(), key=lambda m: m[0])
    distance, km, bearing, road, track = matches[0]
    if len(matches) > 1 and matches[1][0] - distance <= AMBIGUITY_M:
        return {"status": "ambiguous", "weight": 0.0,
                "routes": [m[3]["route"] for m in matches if m[0]-distance <= AMBIGUITY_M]}
    result = dict(route=road["route"], name=road["name"], agency=road["agency"],
                  road_distance_m=round(distance, 1), estimated_km=round(km, 3),
                  ascending_bearing=round(bearing) % 360, weight=0.0, year_be=inventory()["year_be"])
    if road["agency"] == "DRR":
        return dict(result, status="road_total_only", total=road["total"], motorcycles=road["motorcycles"],
                    excluding_mc=road["excluding_mc"])
    c = counter_on_track(road, track, km)
    if not c:
        return dict(result, status="no_local_counter")
    separation = abs(km-c["chainage"])
    # Screening kernel only. No assumption about entry direction, EVs or sales.
    result.update(status="section_match", counter=c, along_km=round(separation, 3),
                  weight=(1-distance/GRID_RADIUS_M)*(1-separation/MAX_ALONG_KM))
    return result


def passenger_section(province, lat, lon):
    """Use two-way passenger counts on a local section only, never full-road totals."""
    if province.lower() not in {"chiang mai", "เชียงใหม่"}:
        return None
    road = road_context(lat, lon)
    if (road["status"] == "section_match" and road["road_distance_m"] <= PIN_RADIUS_M
            and 0 < (road["counter"].get("passenger_aadt") or 0) <= road["counter"]["aadt"]):
        return road
    return None


def highway_aadt(lat, lon):
    evidence = road_context(lat, lon)
    if evidence["status"] == "section_match" and evidence["road_distance_m"] <= PIN_RADIUS_M:
        return evidence["counter"]["aadt"]
    return None


def screen_support(points, year, scenario):
    """Blend only the bounded traffic term on the original one-km support."""
    from collections import Counter
    from .adoption import estimate_fleet_ev_share
    from .heatmap import HEATMAP_CORRIDOR_CAPTURE_FACTOR
    from .location import LocationDemandModel
    from .spatial import SCENARIO_FACTORS

    rate = (estimate_fleet_ev_share(year, "เชียงใหม่") * LocationDemandModel.CHARGE_PROB["highway"]
            * HEATMAP_CORRIDOR_CAPTURE_FACTOR * SCENARIO_FACTORS[scenario])
    statuses = Counter()
    changed = 0
    for point in points:
        ref = road_context(point["lat"], point["lon"])
        statuses[ref["status"]] += 1
        cap = max(0, point.get("poi_score", 0))
        base = max(0, point.get("model_sessions", 0))
        # Smooth saturation for BOTH inputs. A hard min(prior, POI) made
        # all matched counters identical to the generic urban prior.
        def bounded(value):
            return cap*value/(cap+value) if cap > 0 else 0.0
        point["traffic_prior"] = bounded(base)
        if not ref["weight"] or point.get("aadt_source") == "doh_section":
            continue
        road_prior = bounded(ref["counter"]["aadt"] * rate)
        delta = ref["weight"]*(road_prior-point["traffic_prior"])
        if abs(delta) > 1e-8:
            point["traffic_prior"] += delta
            changed += 1
    return {"method": METHOD, "status_counts": dict(statuses), "blended_cells": changed,
            "radius_m": GRID_RADIUS_M, "max_along_km": MAX_ALONG_KM,
            "year_be": inventory()["year_be"], "site_traffic_measured": False}


def map_layer():
    return {"year_be": inventory()["year_be"], "counters": list(counter_locations()),
            "roads": [{"route": r["route"], "agency": r["agency"], "name": r["name"],
                       "tracks": [[p[1:] for p in line] for line in r["tracks"]]}
                      for r in inventory()["roads"] if r["tracks"]]}


def context_text(evidence):
    status = evidence["status"]
    if status == "no_alignment":
        return "ยังไม่มีแนวถนนอ้างอิงในระยะ 500 ม. โปรดตรวจปริมาณรถหน้าพื้นที่"
    if status == "ambiguous":
        return "ใกล้หลายแนวถนน (" + ", ".join(evidence["routes"]) + ") ยังระบุสายทางหน้าพื้นที่ไม่ได้"
    prefix = f'{evidence["route"]} · ห่างแนวถนนประมาณ {evidence["road_distance_m"]:.0f} ม.'
    if status == "road_total_only":
        return (f'{prefix} · ทช. ปี {evidence["year_be"]} ทั้งสาย {evidence["total"]:,} คัน/วัน '
                f'หักจักรยานยนต์เหลือ {evidence["excluding_mc"]:,} คัน/วัน ยังไม่มีตำแหน่งจุดนับ')
    if status == "no_local_counter":
        return f"ทล. {prefix} · ยังไม่มีจุดนับที่จับคู่ได้ใกล้หมุดบนตอนเดียวกัน"
    c = evidence["counter"]
    return (f'ทล. {prefix} · ตอน {c["section"]} กม. {c["km"]} ปี {evidence["year_be"]} '
            f'{c["aadt"]:,} คัน/วัน · จุดนับห่างตามแนวถนนประมาณ {evidence["along_km"]:.2f} กม.')
