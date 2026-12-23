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


if __name__ == "__main__":
    import sys
    results = audit()
    if "--refresh" in sys.argv:
        # Freeze only pre-test features and training totals for the app.
        snapshot = {k:[r["kw"],r["raw"],r["train"],14] for k,r in results["stations"].items()}
        (DATA/"cold_sites_20261105.json").write_text(json.dumps(snapshot,indent=2)+"\n",encoding="utf8")
    print(json.dumps(results, indent=2))
