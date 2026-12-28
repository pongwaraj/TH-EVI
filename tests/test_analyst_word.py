import base64
from io import BytesIO

import pytest
from docx import Document
from docx.shared import Cm
from PIL import Image

from th_evi import analyst_word as word


def image(color, side=642):
    stream = BytesIO()
    Image.new("RGB", (side, side), color).save(stream, "PNG")
    return base64.b64encode(stream.getvalue()).decode()


@pytest.mark.parametrize("owner", [False, True])
@pytest.mark.parametrize("covered", [False, True])
@pytest.mark.parametrize("province,lat,lon,side", [
    ("Chiang Mai", 18.9, 98.95, 642),
    ("Phayao", 19.17, 99.90, 644),
    ("Bangkok", 13.75, 100.50, 626),
])
def test_word_maps(monkeypatch, owner, covered, province, lat, lon, side):
    monkeypatch.setattr(word.spatial, "load_pois_for_province", lambda *args: [])
    monkeypatch.setattr(word.spatial, "load_competitors_for_province", lambda *args: [{"lat": "", "lon": ""}])
    monkeypatch.setattr(word.area_engine, "use_pilot", lambda *args: False)
    monkeypatch.setattr(word, "generate_province_heatmap", lambda *args, **kwargs: {
        "lat_step_deg": .005, "lon_step_deg": .005,
        "points": [{"lat": lat, "lon": lon}] if covered else [],
    })
    pin = word.WordPin(lat=lat, lon=lon, province=province, site="Test site",
                       year=2026, visits=27, competition_map=image("gray", side),
                       heatmap=dict(layer="demand", resolution_km=.5, year=2026, png_base64=image("red", side)))
    doc = Document(BytesIO(word.build(pin, owner)))
    shapes = doc.inline_shapes
    assert "จุดน้ำเงิน" not in doc.element.xml
    if not owner:
        header = doc.sections[0].header
        assert "TCE PROJECT" in header.paragraphs[0].text
        assert len(header._element.xpath(".//w:drawing")) == 1
        assert word.TCE_BLUE in doc.element.xml
        assert ("Heat Map  |" in doc.element.xml) == covered
        assert "ยังไม่มีข้อมูลพิกัดคู่แข่ง DC" in doc.element.xml
    assert len(shapes) == 1 + covered + owner
    if covered:
        for item in (shapes[0], shapes[1]):
            assert item.width == item.height == Cm(8.2)
    else:
        explicit = pin.model_copy(update={"location_only": True, "heatmap": None})
        assert len(Document(BytesIO(word.build(explicit, owner))).inline_shapes) == 1 + owner


@pytest.mark.parametrize("values", [
    dict(visits_low=1), dict(visits_best=10), dict(visits=20, visits_low=21),
    dict(visits=5, visits_best=0), dict(visits=-1), dict(business="unknown")
])
def test_invalid_analyst_inputs(values):
    with pytest.raises(ValueError):
        word.WordPin(lat=18.9, lon=98.95, province="Chiang Mai", **values)


def test_custom_scenarios_and_context(monkeypatch):
    from th_evi.area_returns import compare
    from th_evi.analyst_context import PROFILES, Business
    from typing import get_args
    assert set(PROFILES) == set(get_args(Business))
    pin = word.WordPin(lat=18.907381, lon=98.947295, province="Chiang Mai", site="Mae Rim",
                       business="restaurant", visits_low=11, visits=27, visits_best=35, session_kwh=30,
                       competition_map=image("gray"), location_only=True)
    plan = compare(pin)
    assert [v for _, v, _ in plan.cases] == [11, 27, 35]
    assert [r["energy"]/365 for _, r in plan.rows] == [330, 810, 1050]
    assert "75%" not in plan.basis
    assert [v for _, v, _ in compare(pin.model_copy(update={"visits_low": 0})).cases] == [0, 27, 35]
    original = pin.model_copy(update={"visits_low": None, "visits_best": None})
    assert [float(v) for _, v, _ in compare(original).cases] == [20.25, 27, 33.75]
    nearby = dict(name="Station A", lat=18.909, lon=98.947, station_id="a", active=True)
    monkeypatch.setattr(word.spatial, "load_competitors_for_province",
                        lambda province, include: [nearby, nearby] if include else [])
    monkeypatch.setattr(word.spatial, "load_pois_for_province", lambda *args: [])
    report = word.OwnerReport(pin)
    assert not report.rivals and len(report.local_stations) == 1
    doc = Document(BytesIO(word.build(pin, False)))
    xml = doc.element.xml
    assert "รับประทานอาหาร" in xml and "Station A" in xml and "รอยืนยัน" in xml
    assert "1,050.0" in xml and "810.0" in xml
    assert "ชาร์จ AC ข้ามคืน" in Document(BytesIO(word.build(pin.model_copy(update={"business":"hotel"}), False))).element.xml


def test_shared_analyst_forecast(monkeypatch):
    from decimal import Decimal
    from th_evi import analyst_forecast
    from th_evi.analyst_data import report_snapshot
    from th_evi.analyst_investment import investment
    from th_evi.area_pdf import Pin, Report

    values = tuple(map(Decimal, ("8.53", "11.37", "14.21")))
    monkeypatch.setattr(analyst_forecast, "forecast", lambda *args: (values, "sample"))
    pin = Pin(province="Chiang Mai", lat=18.907381, lon=98.947295, invest_capex=900000)
    report = Report(pin)
    assert report.brief_values[0] == list(values)
    assert report.pin.visits is None
    assert investment(pin, report.proposal)["first"] == values[1]
    for kind in ("word", "owner", "brief", "invest", "pair"):
        snapshot = report_snapshot(report, kind)
        assert snapshot["targets"] == list(map(str, values))
        assert snapshot["station"] == report.proposal.description
        assert "TH-EVI" in snapshot["basis"]
    manual = Report(pin.model_copy(update={"visits": Decimal("27")}))
    assert manual.brief_values[0] == [20.25, 27, 33.75]
    assert manual.system_proposal.demand == values[1]
    assert Report(pin.model_copy(update={"mode": "district"})).proposal.demand is None


@pytest.mark.parametrize("covered", [False, True])
def test_compact_word_restores_archive_exactly(covered, monkeypatch):
    import json
    from hashlib import sha256
    from zipfile import ZipFile

    stored = []
    monkeypatch.setattr(word.analyst_data, "record", lambda *args: stored.append(args[3]))
    monkeypatch.setattr(word.area_engine, "use_pilot", lambda *args: False)
    monkeypatch.setattr(word, "generate_province_heatmap", lambda *args, **kwargs: {
        "lat_step_deg": .005, "lon_step_deg": .005, "points": [{"lat": 19.17, "lon": 99.90}]})
    png = base64.b64decode(image("gray", 644))
    heat = base64.b64decode(image("red", 644)) if covered else b""
    meta = dict(lat=19.17, lon=99.90, province="Phayao", visits=12, mapBytes=len(png),
                location_only=not covered, site="ทดสอบ")
    if covered:
        meta["heatmap"] = dict(layer="net", resolution_km=1, year=2026)
    body = json.dumps(meta).encode() + b"\n" + png + heat
    res = word.compact_word("area", body, None)
    full = res.body
    assets = {"heat": heat, "logo": (word.HERE / "static/tce-logo.png").read_bytes()}
    for offset, key in json.loads(res.headers["X-Word-Spans"]):
        full = full[:offset] + assets[key] + full[offset:]
    assert full == stored[0]
    assert sha256(full).hexdigest() == res.headers["X-Word-SHA256"]
    assert len(res.body) < len(full)
    with ZipFile(BytesIO(full)) as z:
        assert z.testzip() is None
        if covered:
            assert heat in [z.read(n) for n in z.namelist() if n.startswith("word/media/")]


def test_default_map_reuse(monkeypatch):
    import json
    pin = word.WordPin(lat=18.25, lon=98.5, province="Chiang Mai", year=2026)
    data = dict(province=pin.province, year=pin.year, scenario="base", mode="urban",
                resolution_km=1, metadata={"production_method": word.area_engine.METHOD},
                lat_step_deg=1, lon_step_deg=1,
                points=[dict(lat=18.5, lon=98.5, coverage_fragments=[[[18,98],[18.5,99]]]),
                        dict(lat=19.5, lon=98.5)])
    monkeypatch.setattr(word.analyst_data, "recent_map", lambda year: json.dumps(data))
    assert word.cached_coverage(pin, 1) is True
    for lat, result in [(18.5, False), (19.1, True), (20.5, False), (19, None)]:
        assert word.cached_coverage(pin.model_copy(update={"lat":lat}), 1) is result
    for grid in (.25, .5, 2):
        assert word.cached_coverage(pin, grid) is None
    data["year"] -= 1
    assert word.cached_coverage(pin, 1) is None
    monkeypatch.setattr(word.analyst_data, "recent_map", lambda year: None)
    assert word.cached_coverage(pin, 1) is None

def test_recent_display_does_not_extend_expiry(monkeypatch):
    cache = word.analyst_data
    monkeypatch.setattr(cache, "_recent_map", (2026, 101, b"current"))
    monkeypatch.setattr(cache, "shared_map", lambda year: b"db")
    monkeypatch.setattr(cache.time, "time", lambda: 100)
    assert cache.recent_map(2026) == b"current"
    assert cache.recent_map(2027) == b"db"
    monkeypatch.setattr(cache.time, "time", lambda: 101)
    assert cache.recent_map(2026) == b"db"


def test_overlapping_preview_and_word_share_forecast(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from functools import lru_cache
    from threading import Barrier
    from types import SimpleNamespace
    from time import sleep
    from th_evi import analyst_forecast as model

    ready = Barrier(2)
    calls = []

    @lru_cache
    def simulate(*key):
        calls.append(key)
        sleep(.05)
        return (1, 2, 3), "sample"

    def request():
        ready.wait(timeout=5)
        return model.estimate(SimpleNamespace(cm=True, pin=pin))

    pin = word.WordPin(lat=18.25, lon=98.5, province="Chiang Mai")
    monkeypatch.setattr(model, "forecast", simulate)
    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = [pool.submit(request) for _ in range(2)]
        assert first.result() == second.result()
    assert len(calls) == 1


def test_competitor_cache_key_forms():
    lookup = word.spatial.load_competitors_for_province
    lookup.cache_clear()
    try:
        direct = lookup("Chiang Mai", False)
        assert direct is lookup("Chiang Mai", include_nationwide_kml=False)
        context = lookup("Chiang Mai")
        assert context is lookup("Chiang Mai", True)
        assert lookup.cache_info().misses == 2
    finally:
        lookup.cache_clear()
