"""Exploratory correction to the 2026 Chiang Mai legacy point diagnostic only."""
from math import exp, isfinite, log

# (installed DC kW, legacy net visits/day, valid orders, calendar days).
# Post-run-in through Nov 5 inclusive. Replay with audit_chiang_mai_heatmap --orders-dir.
TRAIN = {
    "tce_office": (30, 11.0, 230, 186),
    "tce_ev_grand_siri": (120, 21.7, 227, 14),
    "tce_ev_meta_mall": (720, 19.7, 4875, 130),
}


def fit(rows):
    """Equal station weights. Unit ridge on both terms shrinks towards no correction."""
    pairs = [(log(kw / 120), log(orders / days / base)) for kw, base, orders, days in rows]
    a = len(pairs) + 1
    b = sum(x for x, _ in pairs)
    c = 1 + sum(x*x for x, _ in pairs)
    d = sum(y for _, y in pairs)
    e = sum(x*y for x, y in pairs)
    det = a*c - b*b
    return ((d*c - b*e) / det, (a*e - b*d) / det)


COEFFICIENTS = fit(TRAIN.values())


def calibrated(net, kw, coefficients=COEFFICIENTS):
    if not isfinite(net) or net < 0 or not 30 <= kw <= 720:
        return None
    intercept, slope = coefficients
    return round(net * exp(intercept + slope * log(kw / 120)), 2)


# Matching calendar window (Oct 23 through Nov 5). One prior station
# per group shrinks each mean log residual toward the common power model.
VENUES = {
    "tce_office": ("office", 24, 18.75493, 99.03677),
    "tce_ev_grand_siri": ("residential", 227, 18.803613, 99.030278),
    "tce_ev_meta_mall": ("mall", 690, 18.8222883, 99.0424964),
}
LABELS = {"power": "ใช้กำลังไฟอย่างเดียว", "residential": "อพาร์ตเมนต์ / คอนโด",
          "mall": "คอมมูนิตี้มอลล์ / ศูนย์การค้า", "office": "สำนักงาน / ร้านค้า",
          "tourism": "โรงแรม / แหล่งท่องเที่ยว", "road": "สถานีริมทาง / EV Hub"}
CATEGORIES = {"apartment": "residential", "condo": "residential", "condominium": "residential",
              "mall": "mall", "community_mall": "mall", "shopping_mall": "mall",
              "office": "office", "hotel": "tourism", "tourist_attraction": "tourism",
              "rest_area": "road", "gas_station": "road"}


def offsets(training=TRAIN, coefficients=COEFFICIENTS):
    intercept, slope = coefficients
    groups = {}
    for name, (power, baseline, _, _) in training.items():
        group, orders, *_ = VENUES[name]
        residual = log(orders / 14 / baseline) - intercept - slope * log(power / 120)
        groups.setdefault(group, []).append(residual)
    return {key: sum(values) / (1 + len(values)) for key, values in groups.items()}


def by_venue(net, kw, group, training=TRAIN):
    coefficients = fit(training.values())
    shift = offsets(training, coefficients).get(group, 0)
    return calibrated(net, kw, (coefficients[0] + shift, coefficients[1]))


def infer_group(lat, lon, pois):
    from .spatial import km_between
    if lat is not None and lon is not None:
        for group, _, y, x in VENUES.values():
            if km_between(lat, lon, y, x) <= .05:
                return group
    nearby = {CATEGORIES[p["category"]] for p in pois if p.get("category") in CATEGORIES
              and p.get("distance_km") is not None and p["distance_km"] <= .035}
    return nearby.pop() if len(nearby) == 1 else "power"


def curve(province, year, net, lat=None, lon=None, pois=()):
    if province != "Chiang Mai" or year != 2026 or not isfinite(net) or net <= 0:
        return None
    return dict(version="cm-dc-venue-20261105", legacy=net, intercept=COEFFICIENTS[0],
                slope=COEFFICIENTS[1], min_kw=30, max_kw=720, reference_kw=120,
                group=infer_group(lat, lon, pois), labels=LABELS, offsets=offsets())


def segmented_forecast(site, references):
    """Experimental cold start. Keep road and visitor demand independent of local uplift.

    Site inputs are pre-transfer market components. A venue-specific residual
    is learned only from other venues of that class, never the target orders.
    """
    from .area_returns import CASES

    def split(row):
        sources = row["sources"]
        # Housing and workplaces can also generate repeat destination traffic.
        eligible = {"resident"}
        if row["venue"] in {"residential", "office", "cooperative", "market"}:
            eligible.add("destination")
        local = sum(v for k, v in sources.items() if k in eligible)
        return eligible, local, sum(v for k, v in sources.items() if k not in eligible)

    training = []
    peers = []
    for ref in references:
        _, local, fixed = split(ref)
        # Negative residuals cannot identify a nonzero local multiplier.
        residual = ref["train"]/14 - fixed
        if local > 0 and residual > 0:
            training.append((ref["kw"], local, residual, 1))
            if ref["venue"] == site["venue"]:
                peers.append(training[-1])
    intercept, slope = fit(training)
    shift = sum(log(v/base)-intercept-slope*log(kw/120)
                for kw, base, v, _ in peers)/(1+len(peers))
    eligible, _, _ = split(site)
    multiplier = exp(intercept + slope*log(site["kw"]/120) + shift)
    parts = {k: v*multiplier if k in eligible else v for k,v in site["sources"].items()}
    total = sum(parts.values())
    cap = site["capacity"]
    scale = min(1., cap/total) if total else 1.
    base = min(total, cap)
    return dict(venue=site["venue"], same_venue_peers=len(peers), training_sites=len(training),
                sources={k:v*scale for k,v in parts.items()}, prediction=round(base, 2),
                scenarios={name: round(min(cap, base*float(factor)), 2) for name,factor in CASES})
