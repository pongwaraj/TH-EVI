import pytest
from th_evi import spatial, area_engine
from th_evi.san_sai import tambon, tambons
from th_evi.competition import competitor_evidence


def test_san_sai_references():
    pois = [r for r in spatial.load_pois_for_province("Chiang Mai") if r["poi_id"].startswith("ss_5014")]
    assert len(pois) == 41
    assert {tambon(float(r["lat"]), float(r["lon"])) for r in pois} == set(tambons())
    rows = [r for r in spatial.load_competitors_for_province("Chiang Mai", False)
            if r.get("reviewed_on") == "2026-12-18"]
    assert len({r["station_id"] for r in rows}) == len(rows) == 21
    assert sum(r["kind"] == "dc" for r in rows) == 15
    for row in rows:
        if row["kind"] == "ac" or row.get("access_scope") in ("pending_review", "brand_access_unconfirmed"):
            assert not competitor_evidence(row)["direct_dc_eligible"]


@pytest.mark.parametrize("resolution", [1, .5, .25])
def test_san_sai_surface(resolution):
    d = area_engine.generate_area_surface("Chiang Mai", 2026, "base", resolution, "urban")
    names = {p["san_sai_tambon"] for p in d["points"]
             if p.get("san_sai_tambon") and p["intensity_layers"]["demand"] >= .1}
    assert len(names) == 12 and names == set(tambons())
    for lat, lon in [(18.8485,99.0412),(18.89711,99.01449),(18.92052,98.99385),(18.978114,98.981520)]:
        cell = area_engine.analyze_area_cell(lat,lon,"Chiang Mai",2026,"base","urban",resolution)
        assert cell["eligibility_status"] == "screening_only"
        assert cell["intensity_layers"]["demand"] >= .1
    assert tambon(18.800458,98.969746) is None
