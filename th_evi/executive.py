"""Executive screening. The browser preview and Word export share one cash flow."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D, ROUND_HALF_UP
from functools import lru_cache
import json
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field

from . import area_engine, spatial, traffic
from .charging_profiles import dc_session_energy_status
from .competition import competitor_evidence
from .station_illustration import Layout, Mount, illustration_info, station_png
from .owner_proposal import HeatmapSnapshot
from .site import StationSpec, recommend_station_spec, service_capacity_for_demand

router = APIRouter()
THAI = {en: th for th, en in spatial.THAILAND_PROVINCE_PAIRS}
BANGKOK = timezone(timedelta(hours=7))


class Inputs(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, str_strip_whitespace=True)


class Coordinates(Inputs):
    lat: float = Field(ge=5, le=21)
    lon: float = Field(ge=97, le=106)


class Location(Coordinates):
    resolution_km: Literal[0.25, 0.5] = 0.5
    province: str = Field(default="", max_length=60)


class Approach(Inputs):
    kind: Literal["unknown", "direct", "uturn", "closed"] = "unknown"
    turn: Coordinates | None = None


class Access(Inputs):
    gate: Coordinates
    direction: int = Field(ge=0, le=7)
    forward: Approach
    reverse: Approach


class Survey(Inputs):
    site: Coordinates
    access: Access


class Plan(Inputs):
    demand: D = Field(ge=0, le=5000, decimal_places=2)
    cabinets: int = Field(ge=1, le=12)
    kw: int = Field(ge=10, le=1000)
    bays_per_unit: int = Field(default=2, ge=1, le=12)
    capex: D = Field(default=D("4900000"), gt=0, le=10**9, decimal_places=2)
    growth: D = Field(default=D("15"), ge=0, le=100, decimal_places=2)
    kwh: D = Field(default=D("32"), ge=1, le=200, decimal_places=2)
    price: D = Field(default=D("7.90"), gt=0, le=100, decimal_places=2)
    cost: D = Field(default=D("3"), ge=0, le=100, decimal_places=2)
    platform: D = Field(default=D("5"), ge=0, le=100, decimal_places=2)
    gp: D = Field(default=D(0), ge=0, le=100, decimal_places=4)
    fixed: D = Field(default=D(0), ge=0, le=10**8, decimal_places=2)
    limit_capacity: bool = True
    mount: Literal["auto", "single", "pair", "ground"] = "auto"
    transformer_kva: int | None = Field(default=None, ge=1, le=100000)


class Export(Location):
    customer: str = Field(default="", max_length=90, pattern=r"^[^\x00-\x1f]*$")
    quotation: str = Field(default="", max_length=40, pattern=r"^[^\x00-\x1f]*$")
    contact: str = Field(default="", max_length=90, pattern=r"^[^\x00-\x1f]*$")
    site: str = Field(default="", max_length=90, pattern=r"^[^\x00-\x1f]*$")
    address: str = Field(default="", max_length=120, pattern=r"^[^\x00-\x1f]*$")
    plan: Plan
    heatmap: HeatmapSnapshot
    access: Access | None = None


@router.get("/api/traffic/chiang-mai")
def traffic_layer():
    return traffic.map_layer()


@router.post("/api/traffic/chiang-mai/context")
def traffic_context(pin: Coordinates):
    evidence = traffic.road_context(pin.lat, pin.lon)
    return dict(traffic=evidence, note=traffic.context_text(evidence))


@router.post("/api/traffic/chiang-mai/access")
def summarize_access(survey: Survey):
    gate = survey.access.gate
    def distance(point):
        return spatial.km_between(gate.lat, gate.lon, point.lat, point.lon)*1000
    if distance(survey.site) > 500:
        raise HTTPException(422, "กรุณาเลือกทางเข้าภายใน 500 ม. จากหมุดวิเคราะห์")
    names = ["เหนือ", "ตะวันออกเฉียงเหนือ", "ตะวันออก", "ตะวันออกเฉียงใต้",
             "ใต้", "ตะวันตกเฉียงใต้", "ตะวันตก", "ตะวันตกเฉียงเหนือ"]
    labels = dict(unknown="รอสำรวจ", direct="เข้าได้โดยตรง", closed="เข้าไม่ได้", uturn="ต้องกลับรถ")
    notes = []
    for i, approach in enumerate((survey.access.forward, survey.access.reverse)):
        direction = names[(survey.access.direction + i*4) % 8]
        text = f"รถมุ่งทิศ{direction} {labels[approach.kind]}"
        if approach.turn:
            if approach.kind != "uturn" or distance(approach.turn) < 5:
                raise HTTPException(422, "กรุณาตรวจทิศทางและพิกัดจุดกลับรถ")
            text += f" ห่างทางเข้าแนวตรง {distance(approach.turn):,.0f} ม."
        elif approach.kind == "uturn":
            text += " (ยังไม่ระบุจุดกลับรถ)"
        notes.append(text)
    return dict(note=f"ทางเข้า {gate.lat:.6f}, {gate.lon:.6f} · " + " · ".join(notes),
                gate_context=traffic_context(gate)["note"])


@lru_cache(maxsize=1)
def _anchors():
    # Use local reference points, never treat nearest-neighbour as a boundary.
    result = []
    for province in THAI:
        slug = spatial.PROVINCE_SLUGS[province]
        for filename in (f"district_nodes_{slug}.csv", f"poi_{slug}_seed.csv", f"hot_zones_{slug}.csv"):
            for row in spatial._read_csv(spatial.DATA_DIR / filename):
                lat = spatial._float_or_none(row.get("lat"))
                lon = spatial._float_or_none(row.get("lon"))
                if lat and lon:
                    result.append((lat, lon, province))
    return result


def _province(loc):
    if loc.province:
        if loc.province not in THAI:
            raise HTTPException(422, "กรุณาเลือกจังหวัดในรายการ")
        return loc.province
    distance, province = min(
        ((spatial.km_between(loc.lat, loc.lon, lat, lon), p) for lat, lon, p in _anchors()),
        default=(float("inf"), None),
    )
    if distance > 20:
        raise HTTPException(422, "ไม่พบจุดอ้างอิงใกล้พิกัด กรุณาเลือกจังหวัดแล้ววิเคราะห์อีกครั้ง")
    return province


def nearby_stations(loc, province):
    stations = []
    pilot = area_engine.use_pilot(province)
    for row in spatial.load_competitors_for_province(province, include_nationwide_kml=False):
        lat, lon = (spatial._float_or_none(row.get(k)) for k in ("lat", "lon"))
        if not lat or not lon or str(row.get("dc_fast")).lower() in {"false", "0", "no"}:
            continue
        distance = spatial.km_between(loc.lat, loc.lon, lat, lon)
        if distance > 12:
            continue
        item = competitor_evidence(row)
        if not item["public_active"] or item["charging_type"] in {"ac", "non_dc"}:
            continue
        if pilot and not item["direct_dc_eligible"]:
            continue
        kw, site_kw = item["max_kw"], item["total_site_kw"]
        guns = int(item["guns"]) if item["guns"] else None
        stations.append(dict(name=row.get("display_name") or row.get("name") or "สถานีชาร์จ", network=row.get("network") or row.get("operator") or "—",
                             url=item["source_url"], price=item["price_per_kwh"], hours=item["opening_hours"],
                             compatible=item["compatible_guns"], confirmed=item["direct_dc_eligible"],
                             distance=round(distance, 2), kw=kw, site_kw=site_kw, guns=guns))
    return sorted(stations, key=lambda r: r["distance"])[:5]


@router.get("/executive", include_in_schema=False)
def executive_page():
    return FileResponse(Path(__file__).parent / "static" / "executive.html")


@router.get("/api/executive/options")
def options():
    return {"provinces": THAI, "defaults": Plan(demand=0, cabinets=2, kw=180).model_dump()}


@router.post("/api/executive/analyze")
def analyze(loc: Location):
    province = _province(loc)
    year = datetime.now(BANGKOK).year
    if province == "Phayao":
        from .phayao_water import on_water
        if on_water({"lat": loc.lat, "lon": loc.lon}):
            raise HTTPException(422, "หมุดอยู่ในกว๊านพะเยาตามแนวผิวน้ำในแผนที่ กรุณาเลือกจุดบนบก")
    # Pilot maps are relative scores. Use the point model for sessions, never a cell score.
    screening = None
    traffic = None
    traffic_note = None
    if area_engine.use_pilot(province):
        cell = area_engine.analyze_area_cell(loc.lat, loc.lon, province, year, "base", "urban", loc.resolution_km)
        if cell["eligibility_status"] == "outside_support":
            raise HTTPException(422, "หมุดนี้อยู่นอกพื้นที่ที่มีข้อมูล Heat Map กรุณาเลือกจุดในพื้นที่ที่มีสี")
        screening = dict(cell_id=cell["cell_id"], gross=cell["demand_score"], net=cell["net_opportunity_score"],
                         semantics=cell["score_semantics"], unknown=cell["competition_unknown_count"])
        traffic, traffic_note = cell.get("traffic"), cell.get("traffic_note")
    energy = dc_session_energy_status(province)
    kwh = energy.get("average_session_kwh", float(Plan.model_fields["kwh"].default))
    result = spatial.analyze_click_location(loc.lat, loc.lon, province, year=year,
                                            method="legacy", resolution_km=loc.resolution_km)
    if result["eligibility_status"] == "rejected":
        raise HTTPException(422, "จุดนี้อยู่นอกพื้นที่ประเมินของจังหวัด กรุณาตรวจจังหวัดหรือเลื่อนหมุด")
    net = result["net_sessions_per_day"]
    pois = [p for p in result["top_pois"] if p.get("demand_role") != "analysis_target"
            and p.get("sessions", 0) > 0]
    project = None
    if province == "Chiang Mai":
        source = Path(__file__).resolve().parents[1] / "data" / "jd_plaza_project.json"
        jd = json.loads(source.read_text(encoding="utf8"))
        if spatial.km_between(loc.lat, loc.lon, jd["latitude"], jd["longitude"]) <= jd["match_radius_km"]:
            project = jd
    from .demand_calibration import curve
    return dict(calibration=curve(province, year, net, loc.lat, loc.lon, result["top_pois"]), planned_project=project, province=province, thai=THAI[province], year=year, net=net,
                gross=result["gross_area_demand_sessions"], penalty=result["competitor_penalty_sessions"],
                status=result["eligibility_status"], pois=sorted(pois, key=lambda p: p["distance_km"]),
                screening=screening, traffic=traffic, traffic_note=traffic_note,
                aadt_source=result.get("aadt_source"), aadt=result.get("aadt_used"),
                kwh=kwh, observed_energy=energy["available"],
                stations=nearby_stations(loc, province), recommendation=recommend_station_spec(net, kwh))


def _whole(value):
    return int(value.quantize(D(1), rounding=ROUND_HALF_UP))


@router.get("/api/executive/station.png")
def station_preview(mount: Mount, cabinets: int = Query(ge=1, le=12),
                    bays_per_unit: int = Query(ge=1, le=12)):
    try:
        layout = Layout(cabinets, bays_per_unit, mount)
    except ValueError as exc:
        raise HTTPException(422, "รองรับไม่เกิน 24 ช่องจอดต่อโครงการ") from exc
    return Response(station_png(layout), media_type="image/png",
                    headers={"Cache-Control": "public, max-age=3600"})


@router.post("/api/executive/preview")
def project(plan: Plan):
    return project_with_volume(plan)[0]


def project_with_volume(plan: Plan):
    bays = plan.cabinets * plan.bays_per_unit
    if bays > 24:
        raise HTTPException(422, "รองรับไม่เกิน 24 ช่องจอดต่อโครงการ")
    power = plan.cabinets * plan.kw
    spec = StationSpec(bays, power, plan.kw)
    capacity = service_capacity_for_demand(float(plan.demand), spec, float(plan.kwh))
    # Preserve unrounded volume until display, including in the reference scenario.
    ceiling = min(D(str(capacity["connector_session_capacity"])),
                  D(str(capacity["daily_energy_capacity_kwh"])) / plan.kwh)
    unit_margin = plan.price * (1 - plan.platform / 100) - plan.cost - plan.gp
    energy = sales = surplus = D(0)
    payback_year = months = constrained_year = None
    rows = []
    for year in range(1, 11):
        target = plan.demand * (1 + plan.growth / 100) ** (year - 1)
        if target > ceiling and constrained_year is None:
            constrained_year = year
        served = min(target, ceiling) if plan.limit_capacity else target
        kwh = served * plan.kwh * 365
        if year == 1:
            first_volume = (served, kwh)
        revenue = kwh * plan.price
        cash = kwh * unit_margin - plan.fixed
        if payback_year is None and surplus + cash >= plan.capex:
            payback_year = year
            months = _whole(12 * (year - 1 + (plan.capex - surplus) / cash))
        energy += kwh
        sales += revenue
        surplus += cash
        rows.append([year, f"{served:,.1f}", _whole(kwh), _whole(revenue), _whole(cash),
                     _whole(surplus - plan.capex)])
    payback = "ยังไม่คืนทุนใน 10 ปี"
    if months is not None:
        y, m = divmod(months, 12)
        duration = " ".join(s for s in (f"{y} ปี" if y else "", f"{m} เดือน" if m else "") if s)
        payback = f"ปีที่ {payback_year} ({duration or 'ต่ำกว่า 1 เดือน'})"
    return dict(rows=rows, totals=["รวม", "—", _whole(energy), _whole(sales), _whole(surplus),
                                  _whole(surplus - plan.capex)],
                bays=bays, power=power, illustration=illustration_info(plan), payback_year=payback_year, months=months, payback=payback,
                constrained_year=constrained_year, capacity=float(round(ceiling, 1)),
                recommendation=recommend_station_spec(float(plan.demand), float(plan.kwh))), first_volume


@router.post("/api/executive/report.docx")
def report(req: Export):
    from .executive_word import build_report

    snapshot = req.heatmap.image_stream()
    point = analyze(Location(lat=req.lat, lon=req.lon, province=req.province, resolution_km=req.resolution_km))
    if req.access:
        if point["province"] != "Chiang Mai":
            raise HTTPException(422, "ข้อมูลทางเข้าชุดนี้ใช้เฉพาะจังหวัดเชียงใหม่")
        point["access"] = summarize_access(Survey(site=Coordinates(lat=req.lat, lon=req.lon), access=req.access))
    if req.heatmap.year != point["year"] or req.heatmap.layer != "demand" or req.heatmap.resolution_km != D(str(req.resolution_km)):
        raise HTTPException(422, "กรุณาวิเคราะห์อีกครั้งเพื่ออัปเดต Heat Map")
    data = build_report(req, point, project(req.plan), snapshot, datetime.now(BANGKOK))
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    headers={"Content-Disposition": 'attachment; filename="TH-EVI-Area-Analysis.docx"'})
