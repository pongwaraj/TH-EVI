"""Retrospective checks for the 2026 market. Never tune on the evaluation sites."""
from datetime import date
from functools import lru_cache
import json
from math import isfinite


def errors(actual, predicted):
    if not actual or len(actual) != len(predicted):
        raise ValueError("Missing or misaligned observations")
    if any(not isfinite(v) or v < 0 for series in (actual, predicted) for v in series):
        raise ValueError("Invalid order counts")
    residuals = [p-a for a,p in zip(actual, predicted)]
    absolute = sum(map(abs, residuals))
    return dict(n=len(actual), mae=absolute/len(actual), bias=sum(residuals)/len(actual),
                wape_pct=100*absolute/sum(actual) if sum(actual) else None)


def future_means(rows, training):
    """Recover Nov 6–12 means from cumulative totals with the same run-in cutoff."""
    by_id = {r["station_id"]:r for r in rows}
    if len(by_id) != len(rows):
        raise ValueError("Duplicate station")
    means = {}
    for key, (_, _, count, days) in training.items():
        obs = by_id[key]
        window = obs["analysis_window"]
        if (window["to"] != "2026-11-12" or obs["calendar_days"] != days+7
                or (date(2026,11,6)-date.fromisoformat(window["from"])).days != days
                or obs["meaningful_orders"] < count):
            raise ValueError("Inconsistent station window")
        means[key] = (obs["meaningful_orders"]-count)/7
    return means


def evaluate_sites():
    from .demand_calibration import TRAIN, VENUES
    from .market import DATA, META_ID, capture, field, fit_choice, utility
    from .site_demand import reference_evidence
    source = json.loads((DATA/"chiang_mai_station_demand_runin_20261113.json").read_text())
    actual = future_means(source["stations"], TRAIN)
    energy = reference_evidence("เชียงใหม่")[2]
    if energy["end_date"] >= "2026-10-23":
        raise ValueError("Reference energy overlaps evaluation")
    _, orders, lat, lon = VENUES[META_ID]
    tests = {"tce_office":1, "tce_ev_grand_siri":2}
    scores = {}
    for activity in (False, True):
        ref = field(lat, lon, exclude=META_ID, activity=activity)
        multiplier = fit_choice(ref, utility(120,6), orders/14, energy["mean_connector_kwh_per_order"])
        surfaces = {}
        for key, guns in tests.items():
            _, _, y, x = VENUES[key]
            surfaces[key] = (field(y,x,exclude=key,activity=activity), utility(TRAIN[key][0]/guns,guns))
        for weight in (0., .5, 1.):
            predictions = []
            for surface, appeal in surfaces.values():
                reach = capture(surface, appeal*multiplier**weight)[-1]["effective_bev"]
                predictions.append(reach*1.75*.97/30)
            metric = errors([actual[k] for k in tests], predictions)
            scores.setdefault("activity" if activity else "baseline", []).append(metric)
    return dict(available=True, scores=scores, phayao_validated=False)


@lru_cache(maxsize=1)
def cross_site():
    try:
        return evaluate_sites()
    except (OSError, KeyError, TypeError, ValueError, ArithmeticError):
        # Optional evidence must not take the site forecast offline.
        return dict(available=False, phayao_validated=False)
