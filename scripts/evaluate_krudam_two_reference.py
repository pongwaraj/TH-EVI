"""Reproducible Krudam comparison with two reference stations.

Run with --url https://th-evi.vercel.app to verify the deployed API.
"""
import argparse
import json
from pathlib import Path

import httpx


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url")
    parser.add_argument("--output", default="outputs/krudam_cm/two_reference_result.json")
    args = parser.parse_args()
    request = dict(province="Chiang Mai", lat=18.783399, lon=98.976952, year=2026,
                   allow_traffic_scenario=True, average_session_kwh=30,
                   kernel_radius_km=5, outside_option_weight=1, public_access_assumed=True,
                   station=dict(guns=4, total_site_kw=240, max_kw_per_gun=120,
                                operating_hours=24, availability=.97, mean_active_kw=60,
                                plug_overhead_minutes=5, demand_in_open_hours_share=1),
                   scenarios=[dict(name=n, market_multiplier=m, relative_access_attractiveness=1)
                              for n, m in (("low", .75), ("base", 1), ("best", 1.25))])
    if args.url:
        response = httpx.post(args.url.rstrip("/") + "/api/charging-demand/site-preview",
                              json=request, timeout=150)
        response.raise_for_status()
        result = response.json()
    else:
        from th_evi.api import charging_site_preview, SiteDemandPreviewRequest
        result = charging_site_preview(SiteDemandPreviewRequest(**request))
    fit = result["reference_calibration"]
    assert abs(fit["secondary_reconstructed_visits_per_day"] - 130) < 1e-6
    assert abs(fit["primary_observed_kwh_per_day"] - fit["primary_reconstructed_kwh_per_day"]) < 1e-6
    for row in result["scenarios"]:
        a = row["accounting"]
        assert abs(a["inferred_choice_pool_connector_kwh_per_day"] - sum(
            a[k] for k in ("existing_stations_after", "outside_after",
                            "proposed_station_served", "capacity_unserved"))) < 1e-6
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(dict(request=request, result=result), ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(dict(source=args.url or "local", cases=[
        dict(case=r["name"], visits=r["estimated_charging_visits_per_day"],
             airport_increment=r.get("airport_increment")) for r in result["scenarios"]],
        hub_multiplier=fit["secondary_utility_multiplier"],
        reconstructed_hub_visits=fit["secondary_reconstructed_visits_per_day"])))


if __name__ == "__main__":
    main()
