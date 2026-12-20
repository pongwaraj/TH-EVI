"""Opt-in visitor coverage for multiple destinations and the Kwan urban shore."""
from functools import lru_cache
from math import ceil, fsum

from shapely.geometry import Point, Polygon, mapping
from shapely.affinity import scale

from .competition import distance_km
from .phayao_destination import shoreline

X, Y = 105200, 110700


@lru_cache(maxsize=8)
def frontage(lat, lon, radius_km):
    pin = Point(lon*X, lat*Y)
    ring = shoreline()
    clipped = ring.intersection(pin.buffer(radius_km*1000))
    if clipped.is_empty:
        return None
    arc = min(getattr(clipped, "geoms", [clipped]), key=pin.distance)
    if arc.length == 0:
        return None
    n = ceil(arc.length/50)
    samples = tuple(arc.interpolate((i+.5)/n, normalized=True) for i in range(n))
    land = arc.buffer(radius_km*1000).difference(Polygon(ring))
    return arc, samples, land


def lake_site(site):
    return frontage(site["lat"], site["lon"], site["radius_km"])


def map_sites(province, sites):
    if province not in ("พะเยา", "Phayao"):
        return sites
    result = []
    for s in sites:
        zone = lake_site(s) if s["tier"] == "landmark" else None
        if zone:
            def geo(shape):
                return mapping(scale(shape.simplify(3), xfact=1/X, yfact=1/Y, origin=(0, 0)))
            s = dict(s, shore_area=geo(zone[2]), frontage=geo(zone[0]))
        result.append(s)
    return result


def area_mix(province, sites, lat, lon, options, visitors, rates):
    point = Point(lon*X, lat*Y)
    phayao = province == "พะเยา"
    if phayao and Polygon(shoreline()).covers(point):
        raise ValueError("Pin inside Kwan Phayao water boundary")
    norm = max(1., fsum(rates[s["tier"]] for s in sites))
    matches = []
    for site in sites:
        radius = site["radius_km"]
        zone = lake_site(site) if phayao and site["tier"] == "landmark" else None
        if zone:
            arc, samples, land = zone
            if not land.covers(point):
                continue
            km = point.distance(arc)/1000
            # One allocation across equal-length pieces, independent of vertex density.
            factor = fsum(max(0., 1-(point.distance(p)/(1000*radius))**2)
                          for p in samples)/len(samples)
        else:
            km = distance_km(lat, lon, site["lat"], site["lon"])
            factor = max(0., 1-(km/radius)**2)
        if factor <= 0:
            continue
        share = rates[site["tier"]]/norm
        matches.append(dict(**site, distance_km=km, factor=factor, raw_share=share*factor,
                            shore_km=zone[0].length/1000 if zone else None))
    if not matches:
        return None
    matches.sort(key=lambda s: (-s["raw_share"], s["name"]))
    best = matches[0]
    # A fixed area override is one shared budget, never one per destination.
    if options["area_share"] is not None:
        effective = options["area_share"] * max(s["factor"] for s in matches)
    else:
        effective = best["raw_share"] + (1-options["poi_overlap"]) * fsum(
            s["raw_share"] for s in matches[1:])
    effective = min(1., effective)
    cars = visitors/365 * effective * options["car_share"]/options["occupancy"]
    return dict(**best, matched_sites=matches, allocated_share=effective,
                annual_visitors=visitors, year_be=2568, visitor_cars_daily=cars, **options)
