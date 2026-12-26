"""Replay three cold sites. Only the other two stations train each prediction."""
import json
from pathlib import Path
from statistics import mean

from scripts.backtest_chargex_december import cold_start
from th_evi.demand_calibration import TRAIN, VENUES, fit, calibrated

DATA = Path(__file__).resolve().parents[1]/"data"


def observations():
    records = json.loads((DATA/"chiang_mai_station_demand_runin_20261113.json").read_text(encoding="utf8"))
    result = {}
    for record in records["stations"]:
        key = record["station_id"]
        kw, _, earlier, days = TRAIN[key]
        venue, recent, *_ = VENUES[key]
        if (record["analysis_window"]["to"] != "2026-11-12" or
                record["calendar_days"] != days+7 or not 0 < recent <= earlier
                or record["meaningful_orders"] < earlier):
            raise ValueError("Unexpected observation window")
        result[key] = dict(kw=kw, venue=venue, train=recent, test=record["meaningful_orders"]-earlier)
    if set(result) != set(TRAIN):
        raise ValueError("Incomplete station panel")
    return result


def predict(rows, baselines, held_out):
    training = [(row["kw"], baselines[k], row["train"], 14)
                for k,row in rows.items() if k != held_out]
    return calibrated(baselines[held_out], rows[held_out]["kw"], fit(training))


def audit():
    rows = observations()
    raw = {k:cold_start(k) for k in rows}
    baselines = {k:v[0] for k,v in raw.items()}
    predictions = {k:predict(rows,baselines,k) for k in rows}
    for key,row in rows.items():
        row.update(raw=baselines[key], prediction=predictions[key],
                   actual=row["test"]/7, traffic_source=raw[key][1])
    return dict(stations=rows, **{metric+"_mae":mean(abs(r[metric]-r["actual"]) for r in rows.values())
                                for metric in ("raw","prediction")})


def compare_traffic():
    """Replay the same three pins and seven test days with and without section evidence."""
    from decimal import Decimal
    from th_evi.area_returns import CASES
    rows = observations()
    report = {}
    for flag in (False, True):
        runs = {k: cold_start(k, section_proxy=flag, details=True) for k in rows}
        raw = {k: run["scenarios"][0]["market"]["station_visits"] for k, run in runs.items()}
        sites = {}
        for k, run in runs.items():
            a = run["assumptions"]
            base = predict(rows, raw, k)
            sites[k] = dict(flow=a["flow"], source=a["source"], raw=raw[k],
                            prediction=base, actual=rows[k]["test"]/7,
                            scenarios={name: float(round(Decimal(str(base))*factor, 2))
                                       for name, factor in CASES})
        report["section" if flag else "original"] = dict(
            sites=sites, **{metric+"_mae": mean(abs(r[metric]-r["actual"]) for r in sites.values())
                           for metric in ("raw", "prediction")})
    return report


def segmented_replay(rows, features):
    from th_evi.demand_calibration import segmented_forecast
    raw = {k: sum(f["sources"].values()) for k,f in features.items()}
    sites = {}
    for key, feature in features.items():
        references = [dict(f, train=rows[k]["train"]) for k,f in features.items() if k != key]
        result = segmented_forecast(feature, references)
        result.update(previous=predict(rows, raw, key), actual=rows[key]["test"]/7)
        sites[key] = result
    return dict(sites=sites, **{m+"_mae": mean(abs(r[m]-r["actual"]) for r in sites.values())
                                for m in ("previous","prediction")})


def compare_segments():
    rows = observations()
    features = {}
    for k,r in rows.items():
        market = cold_start(k, section_proxy=True, details=True)["scenarios"][0]["market"]
        features[k] = dict(venue=r["venue"], kw=r["kw"], sources=market["served_sources"],
                           capacity=market["capacity_per_day"])
    return segmented_replay(rows, features)


def later_meta_window(replay):
    """Score frozen predictions only after forecasting, with complete calendar coverage."""
    from datetime import date, timedelta
    site = replay["sites"]["tce_ev_meta_mall"]
    counts = json.loads((DATA/"meta_mall_market_counts.json").read_text())
    ops = json.loads((DATA/"meta_mall_operations_20261217.json").read_text())
    days = [str(date(2026, 11, 13)+timedelta(days=i)) for i in range(35)]
    values = [counts.get(day) for day in days]
    if any(type(x) is not int or x < 0 for x in values):
        raise ValueError("Incomplete daily observations")
    for name, span in (("train", slice(0,21)), ("holdout", slice(21,35))):
        ref = ops[name]
        if (ref["start"], ref["end"], ref["orders"]) != (days[span][0], days[span][-1], sum(values[span])):
            raise ValueError("Station totals do not reconcile")
    return dict(start=days[0], end=days[-1], actual=mean(values),
                daily_mae={key:mean(abs(v-site[key]) for v in values)
                           for key in ("previous", "prediction")},
                weekly_means=[mean(values[i:i+7]) for i in range(0,35,7)])


def temporal_score(counts, start, frozen):
    """Train a station intercept on 60 calendar days and freeze before 30-day scoring.
    Caller must explicitly confirm zero days. Omitted days are unknown.
    """
    from datetime import timedelta
    days = [start + timedelta(days=i) for i in range(90)]
    gaps = [d.isoformat() for d in days if counts.get(d) is None]
    if gaps:
        return dict(missing=gaps)
    values = [counts[d] for d in days]
    if any(type(v) is not int or v < 0 for v in values):
        raise ValueError("Invalid daily count")
    train, test = values[:60], values[60:]
    base = mean(train)
    return dict(train_orders=sum(train), test_orders=sum(test), actual=mean(test),
                scores={name: dict(prediction=x, bias=x-mean(test),
                                   daily_mae=mean(abs(v-x) for v in test))
                        for name,x in (("previous", frozen), ("station", base))})


if __name__ == "__main__":
    import sys
    if "--compare-segments" in sys.argv:
        replay = compare_segments()
        replay["later_meta"] = later_meta_window(replay)
        print(json.dumps(replay, indent=2))
        sys.exit(0)
    if "--compare-traffic" in sys.argv:
        print(json.dumps(compare_traffic(), indent=2))
        sys.exit(0)
    results = audit()
    if "--refresh" in sys.argv:
        # Freeze only pre-test features and training totals for the app.
        snapshot = {k:[r["kw"],r["raw"],r["train"],14] for k,r in results["stations"].items()}
        (DATA/"cold_sites_20261105.json").write_text(json.dumps(snapshot,indent=2)+"\n",encoding="utf8")
    print(json.dumps(results, indent=2))
