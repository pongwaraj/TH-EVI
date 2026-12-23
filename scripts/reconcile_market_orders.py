"""Reconcile public station aggregates. Never store order or customer identifiers."""
from datetime import date, timedelta
import json
from pathlib import Path
from urllib.request import urlopen

DATA = Path(__file__).resolve().parents[1] / "data"
BASE = "https://ev-station-operation-team.vercel.app/api/dashboard/"


def fetch(report, start, end):
    with urlopen(f"{BASE}{report}?from={start}&to={end}", timeout=45) as response:
        return json.load(response)


def period(start, end, counts):
    partner = fetch("partner-insights", start, end)["kpis"]
    customer = fetch("customer-value", start, end)["kpis"]
    orders = partner["meaningfulSessions"]
    unknown = partner["unknownCustomerSessions"]
    included = customer["reportSessions"]
    if orders != included + unknown or orders != sum(counts):
        raise ValueError("Order coverage differs across sources")
    return dict(start=start, end=end, days=len(counts), orders=orders,
                unknown_customer_orders=unknown, energy_sample_orders=included,
                energy_sample_kwh=customer["reportKwh"])


def main():
    counts = json.loads((DATA/"meta_mall_market_counts.json").read_text())
    dates = [str(date(2026, 11, 13) + timedelta(days=i)) for i in range(35)]
    station = fetch("utilization", dates[0], dates[-1])["station"]
    if station["name"] != "Meta Mall" or station["connectorCount"] != 6:
        raise ValueError("Unexpected reference station")
    def window(days):
        return period(days[0], days[-1], [counts[d] for d in days])
    train, test = window(dates[:21]), window(dates[21:])
    if train["unknown_customer_orders"] or not train["orders"] or train["energy_sample_kwh"] <= 0:
        raise ValueError("Incomplete training energy sample")
    result = dict(station=station["name"], source=BASE, train=train, holdout=test)
    (DATA/"meta_mall_operations_20261217.json").write_text(
        json.dumps(result, indent=2)+"\n", encoding="utf8")


if __name__ == "__main__":
    main()
