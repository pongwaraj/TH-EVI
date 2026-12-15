"""Build an offline road reference from DOH counters, DRR route totals and MOT chainage.

Run python -m scripts.build_chiang_mai_traffic [--download]. Only road geometry
survives from TRAMS. Event counts, dates and attributes never enter the model.
"""
import argparse
import csv
from collections import defaultdict
import hashlib
import json
from math import hypot
from pathlib import Path
import re
from statistics import median
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
MOT = "https://datagov.mot.go.th/dataset/7e077ffd-dc4f-4dc6-a71c-0813726f3c12/resource/"
URLS = {
    "cm_accident2023.csv": MOT + "661f2ead-1f28-4cd9-8a67-1bef76b33ef6/download/accident2023.csv",
    "cm_accident2024.csv": MOT + "83e9fae0-5f33-45e7-9a6d-6d5ad2060a08/download/accident2024.csv",
    "cm_accident2025.csv": MOT + "e1db5e93-2b70-4ee4-b6d7-7ead76d14a09/download/accident2025.csv",
    "cm_accident2026.csv": MOT + "4625b7aa-99a4-4dfb-9a0f-6402814d0f2c/download/accident2026.csv",
    "drr_traffic_2568.csv": "https://dataportal.drr.go.th/dataset/3833590c-a0f4-4c99-baf1-8c540aadebb5/resource/0d612f16-e188-4604-b61c-c0da07854ef9/download/2568_traffic_aadt_drr.csv",
}


def key(name):
    return re.sub(r"[\s–—-]", "", name)


def distance(a, b):
    return hypot(111 * (a[1] - b[1]), 105 * (a[2] - b[2]))


def road_chains(samples):
    """Require locally consistent distance and order on the same named section."""
    bins = defaultdict(set)
    for p in samples:
        bins[int(p[0] * 10)].add(p)
    points = []
    for _, group in sorted(bins.items()):
        centre = tuple(round(median(col), n) for col, n in zip(zip(*group), (3, 5, 5)))
        if all(distance(centre, p) <= .12 for p in group):
            points.append(centre)
    # Short chords only. Do not join distant waypoints across a bend or a KM reset.
    links = defaultdict(list)
    for i, a in enumerate(points):
        for b in points[i+1:]:
            span = b[0] - a[0]
            if span > 1.2:
                break
            if span >= .10 and .82*span <= distance(a, b) <= 1.10*span + .025:
                links[a].append(b)
    # Retain a single longest consistent track, then remaining disconnected sections.
    while links:
        paths = {}
        for a in sorted(links, reverse=True):
            paths[a] = [a] + max((paths.get(b, [b]) for b in links[a]), key=len, default=[])
        chain = max(paths.values(), key=lambda c: (len(c), c[-1][0] - c[0][0]))
        if len(chain) < 3:
            break
        if chain[-1][0] - chain[0][0] >= .35:
            yield chain
        def outside(p):
            return p[0] < chain[0][0] or p[0] > chain[-1][0]
        links = {a: [b for b in bs if outside(b)] for a, bs in links.items() if outside(a)}


def build(folder):
    sources = {"aadt_2568.csv": "https://datagov.mot.go.th/dataset/traf62", **URLS}
    output = {"year_be": 2568, "province": "เชียงใหม่", "sources": {}, "roads": []}
    for name, url in sources.items():
        path = (DATA if name == "aadt_2568.csv" else folder) / name
        output["sources"][name] = {"url": url, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    roads = {}
    with (DATA / "aadt_2568.csv").open(encoding="utf-8-sig", newline="") as f:
        for row in csv.reader(f):
            if row[-1].strip() != "เชียงใหม่":
                continue
            route, section, name, km = row[:4]
            ref = roads.setdefault((route, key(name)), dict(agency="DOH", route=route, name=name, counters=[]))
            if ref["counters"] and ref["counters"][0]["section"] != section:
                raise ValueError("Ambiguous section name")
            ref["counters"].append(dict(section=section, km=km, chainage=float(km.replace("+", ".")),
                                        aadt=int(row[14])))
    with (folder / "drr_traffic_2568.csv").open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            code = row["road_code"].strip()
            if not code.startswith("ชม."):
                continue
            total, mc = int(row["sum_AADT"]), int(row["MC"])
            if sum(int(row[k]) for k in list(row)[3:-1]) != total or (code, "") in roads:
                raise ValueError(f"Invalid DRR total or duplicate for {code}")
            roads[code, ""] = dict(agency="DRR", route=code, name=row["road_name"], counters=[],
                                   total=total, motorcycles=mc, excluding_mc=total-mc)
    geometry = defaultdict(set)
    for filename in URLS:
        if not filename.startswith("cm_accident"):
            continue
        with (folder / filename).open(encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                if row["จังหวัด"].strip() != "เชียงใหม่":
                    continue
                code = row["รหัสสายทาง"].strip()
                agency = row["หน่วยงาน"].strip()
                if agency == "กรมทางหลวง" and code.isdigit():
                    road_id = (code, key(row["สายทาง"]))
                elif agency == "กรมทางหลวงชนบท" and code.startswith("ชม."):
                    road_id = (code, "")
                else:
                    continue
                if road_id not in roads:
                    continue
                try:
                    km = float(row.get("KM") or row.get("ก.ม."))
                    lat, lon = float(row["LATITUDE"]), float(row["LONGITUDE"])
                except (TypeError, ValueError):
                    continue
                if 0 <= km < 1000 and 17.1 < lat < 20.3 and 97.8 < lon < 99.7:
                    geometry[road_id].add((km, lat, lon))
    for road_id, road in sorted(roads.items()):
        road["tracks"] = sorted(road_chains(geometry[road_id]))
        output["roads"].append(road)
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", action="store_true", help="Fetch missing public source files")
    folder = ROOT / "tmp"
    if parser.parse_args().download:
        folder.mkdir(exist_ok=True)
        for filename, url in URLS.items():
            if not (folder / filename).exists():
                with urlopen(url, timeout=120) as response:
                    (folder / filename).write_bytes(response.read())
    data = build(folder)
    target = DATA / "chiang_mai_traffic_2568.json"
    target.write_text(json.dumps(data, ensure_ascii=False, indent=1, allow_nan=False) + "\n", encoding="utf8")
    print("Roads with usable geometry", sum(bool(r["tracks"]) for r in data["roads"]))
