from th_evi.phayao_traffic import COOP, match_counter
from th_evi.location import LocationDemandModel
from th_evi.spatial import load_competitors_for_province
from th_evi.competition import competitor_evidence, distance_km


def test_coop_section_proxy():
    model = LocationDemandModel("Phayao")
    assert match_counter(*COOP) is None
    assert model.estimate(*COOP, 2026)["aadt_used"] == 30850
    assert model.estimate(*COOP, 2026, aadt=123)["aadt_used"] == 123
    assert "section_proxy" not in model.estimate(19.166897, 99.905, 2026)["aadt_source"]
    from th_evi.heatmap import generate_province_heatmap
    points = generate_province_heatmap("Phayao", 2026, "base", .5, "urban")["points"]
    cell, = [p for p in points if "section_proxy" in p["aadt_source"]]
    assert cell["aadt_used"] == 30850
    assert distance_km(*COOP, cell["lat"], cell["lon"]) < .36


def test_coop_inventory():
    def nearby(include):
        return [r for r in load_competitors_for_province("Phayao", include_nationwide_kml=include)
                if distance_km(*COOP, float(r["lat"]), float(r["lon"])) <= 5]
    assert len(nearby(False)) == 7
    ac = [r for r in nearby(True) if r.get("connector_summary") == "AC"]
    assert len(ac) == 5
    assert not any(competitor_evidence(r)["direct_dc_eligible"] for r in ac)
