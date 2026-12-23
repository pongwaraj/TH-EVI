"""Offline ChargeX venue refresh. No changes to serving coefficients or customer data."""
import argparse
import csv
from datetime import date, timedelta
from math import exp, log, sqrt
from pathlib import Path
from statistics import mean

from th_evi.demand_calibration import TRAIN, VENUES, COEFFICIENTS, by_venue


def evaluate(station, training, test):
    if not training or not test or any(type(n) is not int or n < 0 for n in training + test):
        raise ValueError("Expected two complete series of non-negative daily counts")
    if sum(training) == 0:
        raise ValueError("Verify station availability before fitting")
    kw, legacy, _, _ = TRAIN[station]
    old = by_venue(legacy, kw, VENUES[station][0])
    intercept, slope = COEFFICIENTS
    power = legacy * exp(intercept + slope * log(kw / 120))
    # Same half log residual as Phase 2, updated only from the training window.
    candidate = round(sqrt(power * mean(training)), 2)
    return dict(station=station, training_days=len(training), training_orders=sum(training),
                test_days=len(test), test_orders=sum(test), actual=round(mean(test), 4),
                phase2=old, candidate=candidate,
                old_daily_mae=round(mean(abs(n-old) for n in test), 4),
                new_daily_mae=round(mean(abs(n-candidate) for n in test), 4))


def run(source):
    with source.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    first = date(2026, 11, 13)
    if [r["date"] for r in rows] != [str(first + timedelta(i)) for i in range(35)]:
        raise ValueError("Expected Nov 13 through Dec 17 exactly once in calendar order")
    key = "tce_ev_meta_mall"
    values = [int(r[key]) for r in rows]
    yield dict(window="2026-12-04/17", **evaluate(key, values[:21], values[21:]))
    for key in TRAIN:
        values = [int(r[key]) for r in rows[-20:]]
        yield dict(window="2026-12-11/17", **evaluate(key, values[:-7], values[-7:]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    args = parser.parse_args()
    for result in run(args.source):
        print(result)
