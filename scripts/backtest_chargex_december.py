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


def meta_cold_start():
    return cold_start("tce_ev_meta_mall")


def cold_start(key, *, section_proxy=False, details=False):
    """No Meta Mall orders, coefficients or observed-transfer model in prediction."""
    from th_evi.api import VisitorOptions, MarketOptions
    from th_evi.market import market_preview
    from th_evi.site_demand import ProposedStation
    from th_evi.traffic_preview import traffic_preview
    from th_evi.tourism import apply_mix

    _, _, lat, lon = VENUES[key]
    kw = TRAIN[key][0]
    guns = {"tce_office":1, "tce_ev_grand_siri":2, "tce_ev_meta_mall":6}[key]
    values = dict(province="Chiang Mai", lat=lat, lon=lon, year=2026,
                  station=ProposedStation(guns=guns, total_site_kw=kw, max_kw_per_gun=kw/guns,
                      operating_hours=24, availability=.97, mean_active_kw=min(60,kw/guns),
                      plug_overhead_minutes=5, demand_in_open_hours_share=1),
                  average_session_kwh=35, kernel_radius_km=3, outside_option_weight=1,
                  scenarios=[dict(name="base", relative_access_attractiveness=1, market_multiplier=1)],
                  public_access_assumed=True)
    result = traffic_preview(**values, exclude_station=key, section_proxy=section_proxy)
    result = apply_mix(result, values, VisitorOptions().model_dump())
    result = market_preview(result, values, MarketOptions(transfer=0).model_dump(),
                            reference={"multiplier":1.}, exclude_station=key)
    if details:
        return result
    return result["scenarios"][0]["market"]["station_visits"], result["assumptions"]["source"]


def meta_audit():
    import json
    cold, source = meta_cold_start()
    counts = json.loads((Path(__file__).resolve().parents[1]/"data/meta_mall_market_counts.json").read_text())
    values = [counts[str(date(2026,11,13)+timedelta(days=i))] for i in range(35)]
    result = evaluate("tce_ev_meta_mall", values[:21], values[21:])
    return dict(result, cold_start=cold, traffic_source=source,
                cold_daily_mae=mean(abs(cold-x) for x in values[21:]))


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
    parser.add_argument("source", type=Path, nargs="?")
    args = parser.parse_args()
    for result in (run(args.source) if args.source else [meta_audit()]):
        print(result)
