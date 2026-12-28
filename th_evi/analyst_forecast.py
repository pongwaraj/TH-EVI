"""Chiang Mai screening inputs shared by Analyst previews and reports."""
from decimal import Decimal
from functools import lru_cache
from threading import Lock
from .competition import distance_km
from .demand_calibration import VENUES, TRAIN, segmented_forecast

# Frozen 2026 section-proxy replay, 35 kWh, 3 km, 14 days through Nov 5.
# Unrounded components before calibration. No destination/airport/visitor increments.
PANEL = {
    "tce_office": (.9136530881998287, .22957254710699834),
    "tce_ev_grand_siri": (2.3126379135591866, .43312576996321883),
    "tce_ev_meta_mall": (5.596654297682743, 15.128865858365227),
}


@lru_cache(maxsize=128)
def forecast(lat, lon, year, business, energy):
    from .api import VisitorOptions, MarketOptions
    from .market import market_preview
    from .site_demand import ProposedStation
    from .traffic_preview import traffic_preview
    from .tourism import apply_mix

    refs = []
    exclude = None
    for key, (resident, through) in PANEL.items():
        venue, orders, y, x = VENUES[key]
        if distance_km(lat, lon, y, x) <= .075:
            exclude = key
            continue
        refs.append(dict(venue=venue, train=orders, kw=TRAIN[key][0],
                         sources=dict(resident=resident, through=through)))
    values = dict(province="Chiang Mai", lat=lat, lon=lon, year=year,
                  station=ProposedStation(2, 120, 60, 24, .97, 60, 5, 1),
                  average_session_kwh=float(energy), kernel_radius_km=3, outside_option_weight=1,
                  scenarios=[dict(name="base", relative_access_attractiveness=1, market_multiplier=1)],
                  public_access_assumed=True)
    run = traffic_preview(**values, exclude_station=exclude, section_proxy=True, local_grid=True)
    run = apply_mix(run, values, VisitorOptions().model_dump())
    run = market_preview(run, values, MarketOptions(transfer=0).model_dump(),
                         reference={"multiplier":1.}, exclude_station=exclude)
    m = run["scenarios"][0]["market"]
    if not m["station_visits"]:
        raise ValueError("No modeled demand")
    result = segmented_forecast(dict(venue=business, kw=120, capacity=m["capacity_per_day"],
                                     sources=m["served_sources"]), refs)
    reason = ("จราจรใช้ค่าตั้งต้น" if run["assumptions"]["source"] == "location_type_default"
              else "ใช้ตัวแทนจราจรบนถนน")
    reason += f" • อ้างอิง {result['training_sites']} สถานี"
    if not result["same_venue_peers"]:
        reason += " • ไม่มีตัวอย่างประเภทเดียวกัน"
    return tuple(Decimal(str(x)) for x in result["scenarios"].values()), reason


def screen(report):
    plan = report.proposal
    values = [v for _, v, _ in plan.cases] if plan.demand is not None else []
    return values, plan.basis.splitlines()[0], plan.confidence


# Concurrent preview and export can both miss lru_cache on a cold worker.
# Bound the number of locks without serializing every site behind one lock.
_forecast_locks = tuple(Lock() for _ in range(64))


def estimate(report):
    p = report.pin
    if not report.cm or p.scenario != "base" or p.mode != "urban":
        return [], "นอกขอบเขตแบบจำลอง", "ประเมินไม่ได้"
    try:
        key = (p.lat, p.lon, p.year, p.business, p.session_kwh)
        with _forecast_locks[hash(key) % len(_forecast_locks)]:
            values, reason = forecast(*key)
    except ValueError:
        return [], "ข้อมูลไม่เพียงพอสำหรับหมุดนี้", "ประเมินไม่ได้"
    return values, f"สถานีอ้างอิง DC 120 kW รวม 2 หัว • 24 ชม. • {p.session_kwh} kWh/ครั้ง", "ต่ำ • "+reason
