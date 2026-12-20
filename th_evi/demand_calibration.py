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


def curve(province, year, net):
    if province != "Chiang Mai" or year != 2026 or not isfinite(net) or net <= 0:
        return None
    return dict(version="cm-dc-20261105", legacy=net, intercept=COEFFICIENTS[0],
                slope=COEFFICIENTS[1], min_kw=30, max_kw=720, reference_kw=120)
