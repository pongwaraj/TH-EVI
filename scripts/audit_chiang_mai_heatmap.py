"""Run from the repository root with python -m scripts.audit_chiang_mai_heatmap."""
from collections import Counter
import json
from math import fsum, isclose
from pathlib import Path
from unittest.mock import patch

from th_evi import area_engine, spatial
from th_evi.charging_profiles import charging_basis_status
from th_evi.competition import competitor_evidence
from th_evi.poi_policy import poi_rule

PROVINCE = "Chiang Mai"
YEAR = 2026
SITES = {
    "one_nimman": (18.800458, 98.969746),
    "malee": (18.810778, 98.963339),
    "tce_ev_meta_mall": (18.8222883, 99.0424964),
    "tce_ev_grand_siri": (18.803613, 99.030278),
    "tce_office": (18.75493, 99.03677),
}


def audit():
    observations = Path(__file__).resolve().parents[1] / "data/chiang_mai_station_demand_runin_20261113.json"
    actual = {row["station_id"]: row for row in json.loads(observations.read_text(encoding="utf8"))["stations"]}
    inventory = spatial.load_competitors_for_province(PROVINCE, False)
    competitors = [competitor_evidence(r) for r in inventory]
    pois = spatial.load_pois_for_province(PROVINCE)
    basis = charging_basis_status(PROVINCE)
    fixed = area_engine.fixed_surface("เชียงใหม่", YEAR, "base", "urban")
    report = dict(year=YEAR, mode="urban", scenario="base", live_osm=False,
                  observed_fleet=basis["observed_fleet"], missing=basis["missing_energy_inputs"],
                  poi_roles=Counter(poi_rule(p.get("category")).role for p in pois),
                  poi_status=Counter(p.get("verification_status") or "unspecified" for p in pois),
                  inventory=len(inventory), eligible=sum(r["direct_dc_eligible"] for r in competitors),
                  anchor_stations=fixed["source_metadata"]["support_anchor_station_count"],
                  incomplete=[r["station_id"] for r in competitors if r["public_active"]
                              and r["charging_type"] in {"dc", "unknown"}
                              and (not r["direct_dc_eligible"] or r["guns"] is None)],
                  source_cells=len(fixed["points"]), accounting=fixed["accounting"],
                  traffic=Counter(p["aadt_source"] for p in fixed["points"]),
                  road_context=fixed["source_metadata"]["traffic"], grids={}, sites={})
    for km in (.25, .5, 1., 2.):
        surface = area_engine.generate_area_surface(PROVINCE, YEAR, "base", km, "urban")
        points = surface["points"]
        sums = [fsum(p[key] for p in points) for key in
                ("demand_score", "competition_score", "net_opportunity_score")]
        expected = [fixed["accounting"][key] for key in
                    ("gross_allocated", "competition_pressure_allocation", "available_allocation")]
        if any(not isclose(a, b, abs_tol=1e-7, rel_tol=0) for a, b in zip(sums, expected)):
            raise ValueError(f"Allocation changed at {km} km")
        report["grids"][km] = dict(cells=len(points), totals=sums)

    for name, (lat, lon) in SITES.items():
        cell = area_engine.analyze_area_cell(lat, lon, PROVINCE, YEAR, "base", "urban", .5)
        if cell["eligibility_status"] != "screening_only":
            raise ValueError(f"No coverage at {name}")
        def legacy():
            return spatial.analyze_click_location(lat, lon, PROVINCE, YEAR, method="legacy", resolution_km=.5)
        point = legacy()
        row = dict(gross=cell["demand_score"], net=cell["net_opportunity_score"],
                   missing=cell["competition_unknown_count"], legacy=point["net_sessions_per_day"],
                   traffic=point["aadt_source"], road_context=cell["traffic_note"])
        if name in actual:
            observed = actual[name]
            others = [r for r in inventory if r["station_id"] != name]
            # For a retrospective comparison only, the station cannot compete against itself.
            with patch.object(spatial, "load_competitors_for_province", return_value=others):
                estimate = legacy()["net_sessions_per_day"]
            mean = observed["mean_orders_per_calendar_day"]
            row.update(days=observed["calendar_days"], actual_mean=mean,
                       median=observed["median_orders_per_calendar_day"], excluded=len(inventory)-len(others),
                       legacy_without_self=estimate, difference_from_mean_pct=100*(estimate/mean-1))
        report["sites"][name] = row
    return report


if __name__ == "__main__":
    # Keep this offline check independent of transient third-party map responses.
    with patch.object(spatial, "_post_json", return_value={"elements": []}):
        print(json.dumps(audit(), ensure_ascii=False, indent=2))
