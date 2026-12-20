"""Conditional station choice with loss queues. No observed market shares implied."""
from math import exp
from pathlib import Path
from functools import lru_cache
import json


@lru_cache(maxsize=1)
def order_profile():
    return json.loads((Path(__file__).resolve().parents[1] / "data" / "meta_mall_order_profile_202607.json").read_text(encoding="utf8"))


@lru_cache(maxsize=512)
def order_energy(power, dwell):
    # Observed session-average power is a proxy, not the vehicle peak.
    bins = order_profile()["kwh_mean_kw_count"]
    return sum(n * min(kwh, min(power, rate) * dwell) for kwh, rate, n in bins) / sum(n for _, _, n in bins)


# EV Station Operation / Meta Mall, dashboard/customer-value (Bangkok dates).
# Normal >= 5 min and >= 1 kWh. Sep-Nov 2026 has 79 daily rows in overview.
# Holdout Dec 1-17: 13,383.68 kWh / 515. Never infer local arrival counts.
META_MALL_KWH = 97886.80 / 3749



def occupancy(load, ports):
    # Erlang B: arrivals finding all bays occupied leave instead of waiting.
    busy = 1.0
    for n in range(1, ports + 1):
        busy = load * busy / (n + load * busy)
    other = load / (1 + load) if ports == 2 else 0
    return busy, other


def simulate(req, result, kw, ports):
    gross = result["gross_area_demand_sessions"]
    rivals = result["competition_weights"]
    hours = req.station_operating_hours
    dwell = req.dwell_minutes / 60
    target = META_MALL_KWH if req.use_meta_energy else req.avg_kwh_per_session
    solo = min(req.vehicle_kw, kw)
    shared = min(req.vehicle_kw, kw / ports)
    # Illustrative fractions of the trading day and of arrivals.
    periods = [("morning", .25, .50), ("day", .50, .20), ("evening", .25, .30)]
    def delivered_at(power):
        return order_energy(power, dwell) if req.use_order_profile else min(target, power*dwell)
    if req.use_order_profile and hours == 24:
        starts = order_profile()["hourly_starts"]
        periods = [(str(h), 1/24, n/sum(starts)) for h, n in enumerate(starts) if n]
    demand = served = energy = 0.
    allocations = [0.] * len(rivals)
    windows = []
    for name, duration, fraction in periods:
        pool = gross * fraction
        # Two charging preferences make substitution depend on rival speed.
        groups = []
        for sensitivity in (.15, .75):
            weights = []
            for r in rivals:
                options = req.market_rivals.get(r["name"], {})
                access = options.get("access", 1.)
                delta = options.get("price_delta", 0.)
                if not (0 <= access <= 1 and -20 <= delta <= 20):
                    raise ValueError("Invalid access or price difference")
                speed = delivered_at(min(r["max_kw"], req.vehicle_kw)) / dwell
                # Remove the old peak power term before applying group utility.
                base = r["competition_weight"] / max(.45, min(r["max_kw"]/120, 2.2))**.45
                weights.append(base * access * exp(-.1 * delta) * (speed/120)**sensitivity)
            groups.append((sensitivity, weights, sum(weights)))
        def split(attempts):
            load = attempts * dwell / (hours * duration)
            busy, overlap = occupancy(load, ports)
            delivered = ((1-overlap)*delivered_at(solo)
                         + overlap*delivered_at(shared))
            selected = []
            for sensitivity, weights, total in groups:
                own = 9 * req.station_availability * (delivered/dwell/120)**sensitivity
                selected.append(pool * .5 * own / (own + total))
            return selected, busy, delivered
        lo, hi = 0., pool
        for _ in range(28):
            mid = (lo+hi)/2
            if sum(split(mid)[0]) > mid:
                lo = mid
            else:
                hi = mid
        selected, busy, delivered = split(hi)
        attempts = sum(selected)
        accepted = attempts * (1-busy)
        demand += attempts
        served += accepted
        energy += accepted * delivered
        windows.append(dict(period=name, busy=busy, served=accepted))
        for choice, (_, weights, total) in zip(selected, groups):
            if total:
                for i, w in enumerate(weights):
                    allocations[i] += (pool*.5-choice) * w / total
    capacity = min(hours*ports*req.station_availability/dwell,
                   hours*kw*req.station_availability*req.station_energy_utilization_ceiling
                   / (energy/served)) if served else 0
    mean_energy = energy/served if served else 0
    served = min(served, capacity)
    return dict(kw=kw, ports=ports, preferred=round(demand,1), served=round(served,1),
                competing=round(gross-round(demand,1),1), capacity=round(capacity,1),
                energy=round(mean_energy,2), daily_kwh=round(served*mean_energy,1),
                periods=windows, allocations=allocations, lost=round(demand-served,2),
                raw_served=served)
