"""Fixed private pilot. Neither the cash-flow input nor the primary forecast is changed."""
import os
from math import isclose, isfinite

from .competition import distance_km
from .site_fleet import site_fleet

REFERENCE_KW = 120
PINS = ((19.17,99.9),(19.166897,99.910588))


def scenario(values, result):
    try:
        anchor = float(os.getenv("TH_EVI_CM_120KW_BENCHMARK", "0"))
        local_mean = float(os.getenv("TH_EVI_PAIR_MEAN", "0"))
    except ValueError:
        return None
    if not all(isfinite(v) and v > 0 for v in (anchor, local_mean)):
        return None
    a=result["assumptions"]
    st=values["station"]
    if (values["year"]!=2026 or values["province"] not in ("พะเยา","Phayao")
            or st.total_site_kw!=REFERENCE_KW or st.max_kw_per_gun!=120 or st.guns!=2
            or st.operating_hours!=24 or st.availability!=.97 or st.mean_active_kw!=60
            or st.plug_overhead_minutes!=5 or st.demand_in_open_hours_share!=1
            or a["average_session_kwh"]!=30 or "direct_visits" in a or "pin_traffic" in a
            or len(result["scenarios"])!=1):
        return None
    if not any(distance_km(values["lat"],values["lon"],y,x)<=.05 for y,x in PINS):
        return None
    row=result["scenarios"][0]
    if row["capacity_limited"] or not isclose(values["scenarios"][0]["market_multiplier"],1):
        return None
    base=row["estimated_charging_visits_per_day"]
    ratio=site_fleet(2026,"Phayao")[0]/site_fleet(2026,"Chiang Mai")[0]
    estimate=anchor*ratio*base/local_mean
    if estimate>min(a["pool"],st.connector_capacity(30)/30):
        return None
    return dict(sessions=estimate,verified=False,method="paired_reference_v1",fleet_ratio=ratio)
