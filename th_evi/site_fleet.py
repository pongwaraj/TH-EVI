"""Paired passenger-car stocks for road and visitor scenarios only."""
import csv
from functools import lru_cache
from pathlib import Path

from . import constants as C
from .adoption import EVAdoptionModel, MIN_YEAR, estimate_fleet_ev_share

DATA = Path(__file__).resolve().parent.parent / "data"


@lru_cache(maxsize=1)
def registry():
    with (DATA / "visitor_origins_256910.csv").open(encoding="utf8") as f:
        rows = list(csv.DictReader(f))
    with (DATA / "tourism_visitors_2568.csv").open(encoding="utf8") as f:
        aliases = {r["name_en"]: r["province"] for r in csv.DictReader(f)}
    stocks = {r["province"]: (int(r["cars"]), int(r["bev"])) for r in rows}
    if (len(rows) != 77 or len(stocks) != 77 or set(stocks) != set(aliases.values())
            or any(not 0 <= bev <= cars or cars <= 0 for cars, bev in stocks.values())):
        raise ValueError("Invalid provincial passenger-car registry")
    return stocks, aliases


def site_province(name):
    return registry()[1].get(name.strip(), C.canonical_province_name(name))


@lru_cache(maxsize=4096)
def site_fleet(year, province):
    """Return (BEV fraction, source). Keep newer matched November pairs."""
    name = site_province(province)
    stocks, _ = registry()
    if year < 2026 or name not in stocks:
        return estimate_fleet_ev_share(year, name), "legacy_model"
    if name in {"เชียงใหม่", "พิษณุโลก"}:
        return estimate_fleet_ev_share(year, name), "DLT_2026_11" + ("_projected" if year > 2026 else "")
    cars, bev = stocks[name]
    if year == 2026:
        return bev / cars, "DLT_2026_10"
    # Scale the existing default annual registrations by fleet size.
    annual = C.PROVINCE_NEW_CAR_RATE.get(name, round(cars * 6200 / 350000))
    model = EVAdoptionModel(name, use_fleet_model=False)
    for y in range(2027, year + 1):
        bev += int(annual * model.get_ev_share(y))
        if y - 14 >= MIN_YEAR:
            bev -= int(annual * model.get_ev_share(y - 14))
        bev = min(cars, max(0, bev))
    return bev / cars, "DLT_2026_10_projected"
