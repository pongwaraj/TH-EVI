"""TH-EVI FastAPI server - EV charging demand forecast for Thailand."""

from __future__ import annotations

import html
import hmac
import json
import logging
import math
import os
from pathlib import Path
from typing import Any, Literal

from . import analyst_auth, analyst_data
from fastapi import Request, Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import Response, FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import or_, text
import uvicorn

from .data import (
    get_chiang_mai_district_population,
    get_cm_highway_aadt,
    load_doh_aadt,
)
from .charging_energy import ChargingWindow, TravelCohort, calculate_daily_energy_budget
from .charging_evidence import normalized_route_preview, route_evidence_catalog
from .charging_profiles import charging_basis_status, observed_bev_fleet, resolve_dc_session_energy
from .site_demand import ProposedStation, preview_site_demand, site_reference_status
from .travel_soc import ChargeOpportunity, DCPowerBand, TravelEvent, VehicleSpec, simulate_travel_soc
from .db import (
    AnalysisResult,
    AnalysisRun,
    BusinessAreaReference,
    CandidateSite,
    ChargerCompetitor,
    CompetitorRecord,
    DistrictNodeReference,
    HeatmapExclusionReference,
    HotZoneReference,
    POIReference,
    ReferenceDatasetRelease,
    SiteAssumption,
    get_database_url,
    session_scope,
)
from . import heatmap as heatmap_module
from .heatmap import generate_chiang_mai_heatmap, generate_province_heatmap
from .location import LANDMARK_DB, LocationDemandModel, StationDemandModel
from .site import (
    CompetitiveCaptureModel,
    Competitor,
    SiteDemandCase,
    SiteReadiness,
    StationSpec,
    recommend_station_spec,
)
from . import spatial as spatial_module
from .reference_sync import serialize_release, sync_province_reference
from .report import generate_location_report
from .executive import router as executive_router
from .phayao_destination import LEAD_FIELDS
from .poi_groups import LABELS, business_group
from .reference_export import map_pois, router as reference_export_router
from .owner_proposal import router as owner_proposal_router
from .owner_area_report import (
    OwnerAreaReportRequest as OwnerAreaReportDocRequest,
    create_owner_area_analysis_pdf,
    create_owner_area_analysis_report,
)
from .owner_project import Plan, render as render_plan
from .spatial import analyze_click_location
from .temporal import analyze_station
from .sales_catalog import overlay
from .sales import router as sales_router


HERE = Path(__file__).resolve().parent
STATIC_DIR = HERE / "static"
STATIC_DIR.mkdir(exist_ok=True)

from .area_pdf import router as area_pdf_router
from .owner_pdf import router as owner_pdf_router
from . import analyst_projects, places_budget, analyst_word

app = FastAPI(title="TH-EVI", version="0.2.0")
app.include_router(analyst_auth.router)
app.include_router(analyst_projects.router)
app.include_router(analyst_word.router, dependencies=[Depends(analyst_auth.same_site), Depends(analyst_auth.reports)])
app.include_router(places_budget.router)
app.get("/api/heatmap/display")(analyst_data.map_payload)
app.include_router(area_pdf_router, dependencies=[Depends(analyst_auth.same_site), Depends(analyst_auth.reports)])
app.include_router(owner_pdf_router, dependencies=[Depends(analyst_auth.same_site), Depends(analyst_auth.reports)])
app.add_middleware(GZipMiddleware, minimum_size=100_000, compresslevel=4)
app.include_router(owner_proposal_router)
app.include_router(executive_router)
app.include_router(reference_export_router)
app.include_router(sales_router)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
logger = logging.getLogger(__name__)

model = LocationDemandModel(province="เชียงใหม่")


class EstimateRequest(BaseModel):
    lat: float
    lon: float
    year: int = 2035
    location_type: str | None = None
    aadt: int | None = None


class ChargingWindowInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    effective_kw: float = Field(..., ge=0, allow_inf_nan=False)
    available_hours: float = Field(..., ge=0, le=24, allow_inf_nan=False)
    efficiency: float = Field(..., gt=0, le=1, allow_inf_nan=False)
    use_fraction: float = Field(..., ge=0, le=1, allow_inf_nan=False)


class TravelCohortInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cohort_id: str = Field(..., min_length=1, max_length=100)
    fleet_share: float = Field(..., ge=0, le=1, allow_inf_nan=False)
    active_day_share: float = Field(..., ge=0, le=1, allow_inf_nan=False)
    daily_km: float = Field(..., ge=0, allow_inf_nan=False)
    battery_kwh_per_km: float = Field(..., gt=0, allow_inf_nan=False)
    home: ChargingWindowInput
    work: ChargingWindowInput
    public_ac: ChargingWindowInput


class ChargingEnergyPreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    province: str = Field(..., min_length=1, max_length=120)
    cohorts: list[TravelCohortInput] = Field(..., min_length=1, max_length=100)
    average_dc_session_kwh: float | None = Field(None, gt=0, allow_inf_nan=False)
    dc_vehicle_efficiency: float = Field(..., gt=0, le=1, allow_inf_nan=False)
    dc_station_efficiency: float = Field(..., gt=0, le=1, allow_inf_nan=False)


class EvidenceRoutePreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    province: str = Field(..., min_length=1, max_length=120)
    origin_id: str = Field(..., min_length=1, max_length=120)
    destination_id: str = Field(..., min_length=1, max_length=120)
    outings_per_week: float = Field(..., ge=0, le=7, allow_inf_nan=False)
    battery_kwh_per_km: float = Field(..., gt=0, le=1, allow_inf_nan=False)
    home_access_share: float = Field(..., ge=0, le=1, allow_inf_nan=False)
    home_energy_share_if_access: float = Field(..., ge=0, le=1, allow_inf_nan=False)
    other_ac_share_of_remaining: float = Field(..., ge=0, le=1, allow_inf_nan=False)
    dc_share_of_remaining: float = Field(..., ge=0, le=1, allow_inf_nan=False)
    dc_vehicle_efficiency: float = Field(..., gt=0, le=1, allow_inf_nan=False)


class SiteTransferStationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    guns: int = Field(..., ge=1, le=100, strict=True)
    total_site_kw: float = Field(..., gt=0, allow_inf_nan=False)
    max_kw_per_gun: float = Field(..., gt=0, allow_inf_nan=False)
    operating_hours: float = Field(..., gt=0, le=24, allow_inf_nan=False)
    availability: float = Field(..., gt=0, le=1, allow_inf_nan=False)
    mean_active_kw: float = Field(..., gt=0, allow_inf_nan=False)
    plug_overhead_minutes: float = Field(..., ge=0, le=120, allow_inf_nan=False)
    demand_in_open_hours_share: float = Field(..., ge=0, le=1, allow_inf_nan=False)


class SiteTransferScenarioInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1, max_length=80)
    relative_access_attractiveness: float = Field(..., ge=0, le=2, allow_inf_nan=False)
    market_multiplier: float = Field(..., ge=0, le=3, allow_inf_nan=False)


class TripProfile(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    weight: float = Field(gt=0, le=100)
    battery_kwh: float = Field(ge=10, le=250)
    start_soc: float = Field(ge=.15, le=1)
    stop_soc: float = Field(ge=.3, le=1)
    kwh_per_km: float = Field(ge=.05, le=.6)


class VisitorOptions(BaseModel):
    area_mode: bool = False
    poi_overlap: float = Field(1., ge=0, le=1)
    trip_profiles: list[TripProfile] = Field(default_factory=list, max_length=8)
    month_weights: list[float] | None = Field(None, min_length=12, max_length=12)
    model_return: bool = False
    next_stop_km: float = Field(150, gt=0, le=2000)
    return_capture: float = Field(.5, ge=0, le=1)
    day_dwell_minutes: float = Field(60, ge=0, le=1440)
    overnight_share: float = Field(.3, ge=0, le=1)
    hotel_substitution: float = Field(.5, ge=0, le=1)
    model_config = ConfigDict(extra="forbid")
    area_share: float | None = Field(None, ge=0, le=1)
    origin_weights: dict[str, float] = Field(default_factory=dict, max_length=77)
    battery_kwh: float = Field(60, ge=10, le=250)
    start_soc: float = Field(.9, ge=.15, le=1)
    kwh_per_km: float = Field(.18, ge=.05, le=.6)
    access_mode: Literal["auto", "both", "one", "detour", "closed"] = "auto"
    detour_km: float = Field(1, ge=0, le=100)
    detour_scale_km: float = Field(3, gt=0, le=100)
    overlap: float = Field(1, ge=0, le=1)
    holiday_weight: float = Field(1.5, ge=.1, le=10)
    festival_weight: float = Field(3, ge=.1, le=20)
    festival_dates: list[str] = Field(default=["01-01", "01-02", "04-13", "04-14", "04-15", "12-31"], max_length=60)
    car_share: float = Field(.70, ge=0, le=1)
    occupancy: float = Field(2.5, ge=1, le=12)
    charge_probability: float = Field(.20, ge=0, le=1)


class RoadGroup(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    share: float = Field(ge=0, le=1)
    bev_share: float | None = Field(None, ge=0, le=1)
    charge_probability: float | None = Field(None, ge=0, le=1)


class RoadGroups(BaseModel):
    model_config = ConfigDict(extra="forbid")
    local: RoadGroup
    transit: RoadGroup
    commercial: RoadGroup


class DirectVisits(BaseModel):
    """Site-specific daily attempts before uptime, hours and capacity, after site choice."""
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    attempts_per_day: float = Field(ge=0, le=100000)
    already_in_road_or_tourism: float = Field(ge=0, le=100000)


class HotelScenario(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    occupancy: float = Field(ge=0, le=1)
    stay_nights: float = Field(ge=1, le=365)
    cars_per_room: float = Field(ge=0, le=2)
    bev_share: float = Field(ge=0, le=1)
    eligible_parking: float = Field(ge=0, le=1)
    choose_and_charge: float = Field(ge=0, le=1)
    overlap: float = Field(ge=0, le=1)


class PinTraffic(BaseModel):
    """Both-direction passenger counts and accessible subset for the same full days."""
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    full_days: int = Field(strict=True, ge=1, le=366)
    total: int = Field(strict=True, ge=1, le=10**9)
    accessible: int = Field(strict=True, ge=0, le=10**9)


class MarketOptions(BaseModel):
    model_config = ConfigDict(extra="forbid")
    daily_km: float = Field(35, ge=0, le=300)
    public_dc_share: float = Field(.25, ge=0, le=1)
    transfer: float = Field(1, ge=0, le=1)
    through_share: float = Field(.5, ge=0, le=1)
    venue: Literal["auto","cooperative","office","residential","market","mall","road","fuel","cafe","general"] = "auto"
    venue_hint: str = Field("", max_length=200)
    members: int = Field(0, ge=0, le=100000, strict=True)
    monthly_visits: float = Field(0, ge=0, le=90)
    member_overlap: float = Field(1, ge=0, le=1)
    regular_share: float | None = Field(None, ge=0, le=1, allow_inf_nan=False)
    origin_mix: bool = True
    local_bev: int | None = Field(None, ge=0, le=10000000, strict=True)
    destination_cars: float = Field(0, ge=0, le=100000, allow_inf_nan=False)
    destination_rate: float = Field(0, ge=0, le=1)
    destination_overlap: float = Field(1, ge=0, le=1)


class SiteDemandPreviewRequest(BaseModel):
    airport_overlap: float = Field(.5, ge=0, le=1, allow_inf_nan=False)
    market: MarketOptions | None = None
    pin_traffic: PinTraffic | None = None
    venue_radius_m: int | None = Field(None, ge=50, le=1000, strict=True)
    hotel_scenario: HotelScenario | None = None
    direct_visits: DirectVisits | None = None
    road_groups: RoadGroups | None = None
    rival_distance: Literal["straight", "outbound", "inbound", "balanced"] = "straight"
    competitor_weights: dict[str, float] = Field(default_factory=dict, max_length=100)
    tourism: VisitorOptions = Field(default_factory=VisitorOptions)
    model_config = ConfigDict(extra="forbid")

    province: str = Field(..., min_length=1, max_length=120)
    lat: float = Field(..., ge=-90, le=90, allow_inf_nan=False)
    lon: float = Field(..., ge=-180, le=180, allow_inf_nan=False)
    year: int = Field(..., ge=2025, le=2050, strict=True)
    allow_traffic_scenario: bool = False
    station: SiteTransferStationInput
    average_session_kwh: float | None = Field(None, gt=0, allow_inf_nan=False)
    kernel_radius_km: float = Field(..., gt=0, le=10, allow_inf_nan=False)
    outside_option_weight: float = Field(..., gt=0, le=100, allow_inf_nan=False)
    scenarios: list[SiteTransferScenarioInput] = Field(..., min_length=1, max_length=10)
    public_access_assumed: bool = Field(..., strict=True)


class DCPowerBandInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    soc_from: float = Field(..., ge=0, le=1, allow_inf_nan=False)
    soc_to: float = Field(..., ge=0, le=1, allow_inf_nan=False)
    connector_kw: float = Field(..., ge=0, allow_inf_nan=False)


class TravelVehicleInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    usable_battery_kwh: float = Field(..., gt=0, allow_inf_nan=False)
    battery_kwh_per_km: float = Field(..., gt=0, allow_inf_nan=False)
    initial_soc: float = Field(..., ge=0, le=1, allow_inf_nan=False)
    reserve_soc: float = Field(..., ge=0, le=1, allow_inf_nan=False)
    ac_max_kw: float = Field(..., ge=0, allow_inf_nan=False)
    dc_bands: list[DCPowerBandInput] = Field(..., max_length=20)


class TravelChargingInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    charger_id: str = Field(..., min_length=1, max_length=120)
    kind: str = Field(..., pattern="^(home|work|public_ac|public_dc)$")
    connector: str = Field(..., pattern="^(ac|dc)$")
    connector_kw: float = Field(..., ge=0, allow_inf_nan=False)
    vehicle_efficiency: float = Field(..., gt=0, le=1, allow_inf_nan=False)
    station_efficiency: float = Field(..., gt=0, le=1, allow_inf_nan=False)
    trigger_soc: float = Field(..., ge=0, le=1, allow_inf_nan=False)
    target_soc: float = Field(..., ge=0, le=1, allow_inf_nan=False)
    plug_overhead_hours: float = Field(..., ge=0, le=24, allow_inf_nan=False)


class TravelEventInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: str = Field(..., min_length=1, max_length=120)
    kind: str = Field(..., pattern="^(trip|dwell)$")
    start_hour: float = Field(..., ge=0, le=24, allow_inf_nan=False)
    end_hour: float = Field(..., ge=0, le=24, allow_inf_nan=False)
    origin: str = Field(..., min_length=1, max_length=120)
    destination: str = Field(..., min_length=1, max_length=120)
    distance_km: float = Field(..., ge=0, allow_inf_nan=False)
    charging: TravelChargingInput | None


class TravelSOCPreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    province: str = Field(..., min_length=1, max_length=120)
    vehicle: TravelVehicleInput
    itinerary: list[TravelEventInput] = Field(..., min_length=1, max_length=96)
    days: int = Field(..., ge=1, le=90, strict=True)
    warmup_days: int = Field(..., ge=0, le=30, strict=True)
    trace_limit: int = Field(500, ge=0, le=2000, strict=True)


class CandidateSiteInput(BaseModel):
    name: str = Field(..., min_length=1, max_length=160)
    lat: float
    lon: float
    province: str = "เชียงใหม่"
    district: str | None = None
    zone: str | None = None
    notes: str | None = None


class SiteAssumptionInput(BaseModel):
    location_type: str | None = None
    aadt: int | None = None
    station_format: str = "community_mall"
    guns: int = Field(4, ge=1, le=100)
    total_site_kw: float = Field(360.0, gt=0)
    max_kw_per_gun: float = Field(120.0, gt=0)
    parking_capacity: int = Field(12, ge=0)
    visibility_from_road: float = Field(0.6, ge=0, le=1)
    access_ease: float = Field(0.6, ge=0, le=1)
    roadside_frontage: bool = False
    signage_quality: float = Field(0.6, ge=0, le=1)
    tenant_strength: float = Field(0.6, ge=0, le=1)
    inside_parking_structure: bool = False
    opening_age_days: int | None = Field(None, ge=0)
    avg_kwh_per_session: float = Field(32.0, gt=0)
    price_per_kwh: float = Field(6.5, gt=0)


class CompetitorInput(BaseModel):
    name: str = Field(..., min_length=1, max_length=160)
    lat: float | None = None
    lon: float | None = None
    distance_km: float = Field(..., ge=0)
    guns: int = Field(2, ge=1)
    max_kw: float = Field(120.0, gt=0)
    brand_score: float = Field(1.0, ge=0.2, le=2.0)
    price_score: float = Field(1.0, ge=0.4, le=1.6)
    access_score: float = Field(1.0, ge=0.2, le=1.8)
    visibility_score: float = Field(1.0, ge=0.2, le=1.8)
    same_corridor: bool = True


class SiteAnalysisRequest(BaseModel):
    site: CandidateSiteInput
    assumptions: SiteAssumptionInput = Field(default_factory=SiteAssumptionInput)
    competitors: list[CompetitorInput] = Field(default_factory=list)
    year: int = Field(2030, ge=2025, le=2050)
    scenario: str = Field("base", pattern="^(conservative|base|upside)$")


class ClickAnalysisRequest(BaseModel):
    lat: float = Field(..., ge=-90, le=90, allow_inf_nan=False)
    lon: float = Field(..., ge=-180, le=180, allow_inf_nan=False)
    province: str = "Chiang Mai"
    year: int = Field(2030, ge=2025, le=2050)
    scenario: str = Field("base", pattern="^(conservative|base|upside)$")
    mode: str = Field("urban", pattern="^(urban|community|district)$")
    avg_kwh_per_session: float = Field(32.0, gt=0)
    price_per_kwh: float = Field(6.8, gt=0)
    method: str = Field("auto", pattern="^(auto|pilot|legacy)$")
    resolution_km: float = Field(1.0, ge=0.25, le=5, allow_inf_nan=False)


class SurveyUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    name: str | None = Field(None, min_length=1, max_length=160)
    survey_result: str | None = Field(None, max_length=4000)
    assigned_to: str | None = Field(None, max_length=120)
    status: Literal["shortlisted", "surveying", "surveyed", "rejected"] | None = None


class PlanningShortlistRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, allow_inf_nan=False)
    province: str = Field(..., min_length=1, max_length=120)
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    recorded_by: str = Field(..., min_length=1, max_length=120)
    site_name: str | None = Field(None, max_length=160)
    recommendation_spec: str | None = Field(None, max_length=120)
    metric_label: str | None = Field(None, max_length=80)
    metric_value: float | None = None
    daily_kwh: float | None = None
    note: str | None = Field(None, max_length=1000)


class ReferenceRecordRequest(BaseModel):
    values: dict[str, Any] = Field(default_factory=dict)


class ReferenceReleaseRequest(BaseModel):
    province: str = Field(..., min_length=1, max_length=120)
    publish: bool = False
    actor: str = Field("data_admin", min_length=1, max_length=120)


class OwnerAreaAnalysisReportRequest(BaseModel):
    report_type: str = Field("owner-area-analysis", max_length=80)
    site_name: str | None = Field(None, max_length=160)
    province: str = Field(..., min_length=1, max_length=120)
    lat: float
    lon: float
    mode: str = Field("urban", pattern="^(urban|community|district)$")
    scenario: str = Field("base", pattern="^(conservative|base|upside)$")
    start_year: int = Field(2026, ge=2025, le=2050)
    end_year: int = Field(2035, ge=2025, le=2055)
    avg_kwh_per_session: float = Field(35.0, gt=0)
    price_per_kwh: float = Field(7.9, gt=0)
    electricity_cost_per_kwh: float = Field(4.0, ge=0)
    cpo_gp_rate: float = Field(0.08, ge=0, le=1)
    annual_o_and_m: float = Field(36000.0, ge=0)
    project_capex_ex_vat: float = Field(1000000.0, ge=0)
    perception_factor: float = Field(0.85, ge=0, le=1.5)
    recommended_spec: str | None = Field(None, max_length=160)
    metric_label: str | None = Field(None, max_length=80)
    metric_value: float | None = None
    owner_gp_per_kwh: float = Field(0.25, ge=0)
    note: str | None = Field(None, max_length=1000)
    station_guns: int | None = Field(None, ge=1)
    station_total_site_kw: float | None = Field(None, gt=0)
    station_max_kw_per_gun: float | None = Field(None, gt=0)
    option_mode: Literal["standard", "single", "comparison"] = "standard"
    comparison_kw: int | None = None
    use_order_profile: bool = False
    use_meta_energy: bool = False
    observed_market_sessions: float | None = Field(None, gt=0, le=100000)
    market_rivals: dict[str, dict[str, float]] = Field(default_factory=dict)
    dwell_minutes: float | None = Field(None, ge=5, le=1440)
    vehicle_kw: float = Field(120, gt=0, le=1000)
    station_operating_hours: float = Field(24.0, gt=0, le=24)
    station_availability: float = Field(0.95, gt=0, le=1)
    station_energy_utilization_ceiling: float = Field(0.85, gt=0, le=1)


def _dump_model(model_obj: BaseModel) -> dict[str, Any]:
    if hasattr(model_obj, "model_dump"):
        return model_obj.model_dump()
    return model_obj.dict()


def _json_safe(value: Any) -> Any:
    """Convert model output into strict JSON-safe values."""
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {key: _json_safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_safe(item) for item in value]
    return value


def _planning_key(province: str, lat: float, lon: float) -> str:
    return f"{province.strip().lower()}:{lat:.4f}:{lon:.4f}"


def _serialize_planning_site(site: CandidateSite) -> dict[str, Any]:
    return {
        "id": site.id,
        "name": site.name,
        "lat": site.lat,
        "lon": site.lon,
        "province": site.province,
        "district": site.district,
        "zone": site.zone,
        "notes": site.notes,
        "created_by": site.created_by,
        "assigned_to": site.assigned_to,
        "survey_result": site.survey_result,
        "source": site.source,
        "status": site.status,
        "planning_key": site.planning_key,
        "active": site.active,
        "created_at": site.created_at.isoformat(),
    }


REFERENCE_LAYER_CONFIG: dict[str, dict[str, Any]] = {
    "poi": {
        "label_th": "POI",
        "model": POIReference,
        "natural_key": "poi_id",
        "province_field": "province",
        "list_fields": ["poi_id", "name", "category", "district", "confidence", "verification_status", "active", "updated_at", "updated_by"],
        "form_fields": [
            {"name": "poi_id", "label_th": "POI ID", "type": "text", "required": True},
            {"name": "province", "label_th": "จังหวัด", "type": "text", "required": True},
            {"name": "district", "label_th": "อำเภอ", "type": "text"},
            {"name": "name", "label_th": "ชื่อ", "type": "text", "required": True},
            {"name": "category", "label_th": "ประเภท", "type": "text", "required": True},
            {"name": "lat", "label_th": "ละติจูด", "type": "number", "required": True},
            {"name": "lon", "label_th": "ลองจิจูด", "type": "number", "required": True},
            {"name": "demand_role", "label_th": "บทบาท demand", "type": "text"},
            {"name": "radius_km", "label_th": "รัศมี กม.", "type": "number"},
            {"name": "weight", "label_th": "น้ำหนัก", "type": "number"},
            {"name": "source_url", "label_th": "Source URL", "type": "text"},
            {"name": "verification_status", "label_th": "สถานะตรวจสอบ", "type": "text"},
            {"name": "verification_note", "label_th": "Verification note", "type": "textarea"},
            {"name": "confidence", "label_th": "ความมั่นใจ", "type": "text"},
            {"name": "updated_by", "label_th": "Updated by", "type": "text"},
            {"name": "notes", "label_th": "หมายเหตุ", "type": "textarea"},
        ],
        "defaults": {"verification_status": "seed_needs_verification", "confidence": "medium", "active": True},
    },
    "competitors": {
        "label_th": "Competitors",
        "model": ChargerCompetitor,
        "natural_key": "station_id",
        "province_field": "province",
        "list_fields": ["station_id", "name", "network", "operator", "verification_status", "confidence", "active", "updated_at", "updated_by"],
        "form_fields": [
            {"name": "station_id", "label_th": "Station ID", "type": "text", "required": True},
            {"name": "province", "label_th": "จังหวัด", "type": "text", "required": True},
            {"name": "district", "label_th": "อำเภอ", "type": "text"},
            {"name": "name", "label_th": "ชื่อสถานี", "type": "text", "required": True},
            {"name": "network", "label_th": "เครือข่าย", "type": "text"},
            {"name": "operator", "label_th": "ผู้ให้บริการ", "type": "text"},
            {"name": "lat", "label_th": "ละติจูด", "type": "number", "required": True},
            {"name": "lon", "label_th": "ลองจิจูด", "type": "number", "required": True},
            {"name": "plug_count", "label_th": "จำนวนหัว", "type": "integer"},
            {"name": "gun_count", "label_th": "จำนวน gun", "type": "integer"},
            {"name": "max_kw", "label_th": "kW สูงสุด", "type": "number"},
            {"name": "open_hours", "label_th": "เวลาทำการ", "type": "text"},
            {"name": "source_url", "label_th": "Source URL", "type": "text"},
            {"name": "verification_status", "label_th": "สถานะตรวจสอบ", "type": "text"},
            {"name": "verification_note", "label_th": "Verification note", "type": "textarea"},
            {"name": "confidence", "label_th": "ความมั่นใจ", "type": "text"},
            {"name": "updated_by", "label_th": "Updated by", "type": "text"},
            {"name": "notes", "label_th": "หมายเหตุ", "type": "textarea"},
        ],
        "defaults": {"verification_status": "seed_needs_verification", "confidence": "low", "active": True},
    },
    "business-areas": {
        "label_th": "Business Areas",
        "model": BusinessAreaReference,
        "natural_key": "business_area_id",
        "province_field": "province",
        "list_fields": ["business_area_id", "name", "area_type", "location_type", "confidence", "active", "updated_at", "updated_by"],
        "form_fields": [
            {"name": "business_area_id", "label_th": "Business Area ID", "type": "text", "required": True},
            {"name": "province", "label_th": "จังหวัด", "type": "text", "required": True},
            {"name": "name", "label_th": "ชื่อพื้นที่", "type": "text", "required": True},
            {"name": "area_type", "label_th": "ชนิดพื้นที่", "type": "text", "required": True},
            {"name": "center_lat", "label_th": "ละติจูดศูนย์กลาง", "type": "number", "required": True},
            {"name": "center_lon", "label_th": "ลองจิจูดศูนย์กลาง", "type": "number", "required": True},
            {"name": "radius_km", "label_th": "รัศมี กม.", "type": "number", "required": True},
            {"name": "demand_pool_conservative", "label_th": "Demand conservative", "type": "number"},
            {"name": "demand_pool_base", "label_th": "Demand base", "type": "number"},
            {"name": "demand_pool_upside", "label_th": "Demand upside", "type": "number"},
            {"name": "location_type", "label_th": "ประเภททำเล", "type": "text"},
            {"name": "source_url", "label_th": "Source URL", "type": "text"},
            {"name": "verification_note", "label_th": "Verification note", "type": "textarea"},
            {"name": "confidence", "label_th": "ความมั่นใจ", "type": "text"},
            {"name": "last_verified_date", "label_th": "วันที่ยืนยันล่าสุด", "type": "text"},
            {"name": "updated_by", "label_th": "Updated by", "type": "text"},
            {"name": "notes", "label_th": "หมายเหตุ", "type": "textarea"},
        ],
        "defaults": {"confidence": "medium", "active": True},
    },
    "heatmap-exclusions": {
        "label_th": "Heatmap Exclusions",
        "model": HeatmapExclusionReference,
        "natural_key": "exclusion_id",
        "province_field": "province",
        "list_fields": ["exclusion_id", "name", "exclusion_type", "confidence", "active", "updated_at", "updated_by"],
        "form_fields": [
            {"name": "exclusion_id", "label_th": "Exclusion ID", "type": "text", "required": True},
            {"name": "province", "label_th": "จังหวัด", "type": "text", "required": True},
            {"name": "name", "label_th": "ชื่อพื้นที่ตัดออก", "type": "text", "required": True},
            {"name": "center_lat", "label_th": "ละติจูดศูนย์กลาง", "type": "number", "required": True},
            {"name": "center_lon", "label_th": "ลองจิจูดศูนย์กลาง", "type": "number", "required": True},
            {"name": "radius_km", "label_th": "รัศมี กม.", "type": "number", "required": True},
            {"name": "exclusion_type", "label_th": "ประเภทการตัดออก", "type": "text"},
            {"name": "source_url", "label_th": "Source URL", "type": "text"},
            {"name": "verification_note", "label_th": "Verification note", "type": "textarea"},
            {"name": "confidence", "label_th": "ความมั่นใจ", "type": "text"},
            {"name": "last_verified_date", "label_th": "วันที่ยืนยันล่าสุด", "type": "text"},
            {"name": "updated_by", "label_th": "Updated by", "type": "text"},
            {"name": "reason", "label_th": "เหตุผล", "type": "textarea"},
        ],
        "defaults": {"confidence": "medium", "active": True},
    },
    "hot-zones": {
        "label_th": "Hot Zones",
        "model": HotZoneReference,
        "natural_key": "zone_id",
        "province_field": "province",
        "list_fields": ["zone_id", "name", "heat_rank", "competition_pressure", "confidence", "active", "updated_at", "updated_by"],
        "form_fields": [
            {"name": "zone_id", "label_th": "Zone ID", "type": "text", "required": True},
            {"name": "province", "label_th": "จังหวัด", "type": "text", "required": True},
            {"name": "name", "label_th": "ชื่อโซน", "type": "text", "required": True},
            {"name": "center_lat", "label_th": "ละติจูดศูนย์กลาง", "type": "number", "required": True},
            {"name": "center_lon", "label_th": "ลองจิจูดศูนย์กลาง", "type": "number", "required": True},
            {"name": "radius_km", "label_th": "รัศมี กม.", "type": "number", "required": True},
            {"name": "heat_rank", "label_th": "อันดับความร้อน", "type": "integer"},
            {"name": "demand_pool_conservative", "label_th": "Demand conservative", "type": "number"},
            {"name": "demand_pool_base", "label_th": "Demand base", "type": "number"},
            {"name": "demand_pool_upside", "label_th": "Demand upside", "type": "number"},
            {"name": "competition_pressure", "label_th": "แรงกดดันการแข่งขัน", "type": "text"},
            {"name": "source_url", "label_th": "Source URL", "type": "text"},
            {"name": "verification_note", "label_th": "Verification note", "type": "textarea"},
            {"name": "confidence", "label_th": "ความมั่นใจ", "type": "text"},
            {"name": "last_verified_date", "label_th": "วันที่ยืนยันล่าสุด", "type": "text"},
            {"name": "updated_by", "label_th": "Updated by", "type": "text"},
            {"name": "capture_notes", "label_th": "คำอธิบาย", "type": "textarea"},
        ],
        "defaults": {"confidence": "medium", "active": True},
    },
    "district-nodes": {
        "label_th": "District Nodes",
        "model": DistrictNodeReference,
        "natural_key": "node_id",
        "province_field": "province",
        "list_fields": ["node_id", "district_name", "name", "node_type", "confidence", "active", "updated_at", "updated_by"],
        "form_fields": [
            {"name": "node_id", "label_th": "Node ID", "type": "text", "required": True},
            {"name": "province", "label_th": "จังหวัด", "type": "text", "required": True},
            {"name": "district_name", "label_th": "อำเภอ", "type": "text", "required": True},
            {"name": "name", "label_th": "ชื่อจุดศูนย์กลาง", "type": "text", "required": True},
            {"name": "node_type", "label_th": "ประเภท node", "type": "text", "required": True},
            {"name": "lat", "label_th": "ละติจูด", "type": "number", "required": True},
            {"name": "lon", "label_th": "ลองจิจูด", "type": "number", "required": True},
            {"name": "radius_km", "label_th": "รัศมี กม.", "type": "number"},
            {"name": "confidence_multiplier", "label_th": "ตัวคูณความมั่นใจ", "type": "number"},
            {"name": "source_url", "label_th": "Source URL", "type": "text"},
            {"name": "verification_note", "label_th": "Verification note", "type": "textarea"},
            {"name": "confidence", "label_th": "ความมั่นใจ", "type": "text"},
            {"name": "updated_by", "label_th": "Updated by", "type": "text"},
            {"name": "notes", "label_th": "หมายเหตุ", "type": "textarea"},
        ],
        "defaults": {"confidence": "medium", "active": True},
    },
}


def _reference_config(layer: str) -> dict[str, Any]:
    config = REFERENCE_LAYER_CONFIG.get(layer)
    if not config:
        raise HTTPException(status_code=404, detail="Unknown reference layer")
    return config


def _serialize_reference_row(layer: str, row: Any) -> dict[str, Any]:
    config = _reference_config(layer)
    values = {
        "id": row.id,
        "active": getattr(row, "active", True),
        "natural_key": getattr(row, config["natural_key"], None),
    }
    field_names = {field["name"] for field in config["form_fields"]}
    field_names.update(config["list_fields"])
    field_names.update({"province", config["natural_key"]})
    for name in field_names:
        if hasattr(row, name):
            values[name] = getattr(row, name)
    return _json_safe(values)


def _coerce_reference_value(field_type: str, value: Any) -> Any:
    if value in (None, ""):
        return None
    if field_type == "integer":
        return int(value)
    if field_type == "number":
        return float(value)
    if field_type == "boolean":
        if isinstance(value, bool):
            return value
        return str(value).strip().lower() in {"1", "true", "yes", "on"}
    return str(value)


def _assign_reference_values(config: dict[str, Any], obj: Any, values: dict[str, Any]) -> None:
    field_map = {field["name"]: field for field in config["form_fields"]}
    for name, field in field_map.items():
        if name not in values:
            continue
        coerced = _coerce_reference_value(field["type"], values.get(name))
        if field.get("required") and coerced in (None, ""):
            raise HTTPException(status_code=400, detail=f"{name} is required")
        setattr(obj, name, coerced)
    if "active" in values and hasattr(obj, "active"):
        setattr(obj, "active", _coerce_reference_value("boolean", values.get("active")))


def _reference_display_name(row: Any) -> str:
    return getattr(row, "name", None) or getattr(row, "district_name", None) or ""


def _duplicate_reference_values(config: dict[str, Any], row: Any) -> dict[str, Any]:
    values = {}
    for field in config["form_fields"]:
        name = field["name"]
        values[name] = getattr(row, name, None)
    natural_key = config["natural_key"]
    current_key = getattr(row, natural_key, "")
    values[natural_key] = f"{current_key}_copy"
    if "name" in values and values["name"]:
        values["name"] = f"{values['name']} (Copy)"
    values["updated_by"] = "local_admin"
    values["active"] = getattr(row, "active", True)
    return values


def _clear_reference_caches() -> None:
    analyst_data.shared_map(None)
    from .analyst_forecast import forecast
    forecast.cache_clear()
    from .market import calibration
    calibration.cache_clear()
    from .area_engine import clear_caches
    from .place_search import clear_cache
    clear_cache()
    clear_caches()
    spatial_module._has_published_database_release.cache_clear()
    spatial_module.load_pois_for_province.cache_clear()
    spatial_module.load_competitors_for_province.cache_clear()
    spatial_module.load_hot_zones_for_province.cache_clear()
    spatial_module.load_business_areas_for_province.cache_clear()
    spatial_module.load_heatmap_exclusions_for_province.cache_clear()
    spatial_module.load_district_nodes_for_province.cache_clear()
    spatial_module.load_enriched_district_nodes.cache_clear()
    heatmap_module.generate_province_heatmap.cache_clear()


def _require_reference_admin_access(token: str | None) -> None:
    """Fail closed when the Data Admin credential is missing or invalid."""
    expected = os.getenv("TH_EVI_ADMIN_TOKEN")
    if not expected:
        raise HTTPException(
            status_code=503,
            detail="Data Admin is not configured. Set TH_EVI_ADMIN_TOKEN before using it.",
        )
    if not token or not hmac.compare_digest(token, expected):
        raise HTTPException(status_code=403, detail="Data Admin authorization is required.")


def _reference_release_slug(province: str) -> str:
    slug = spatial_module._slug_for_province(province)
    if slug:
        return slug
    if province in spatial_module.SLUG_TO_CANONICAL_PROVINCE:
        return province
    raise HTTPException(status_code=404, detail="Province is not configured for Data Admin releases.")


def _station_type_for_queue(location_type: str | None, station_format: str) -> str:
    if location_type in {"highway", "destination", "city_center"}:
        return location_type
    if station_format in {"highway_hub", "roadside_destination"}:
        return "highway"
    if station_format in {"mall_surface_lot", "community_mall"}:
        return "destination"
    return "urban_hub"


def _compute_site_analysis(
    request: SiteAnalysisRequest,
    raw_factor: float = 1.0,
    scenario_label: str | None = None,
) -> dict[str, Any]:
    site_in = request.site
    assumption = request.assumptions

    location_model = LocationDemandModel(province=site_in.province)
    location_result = location_model.estimate(
        site_in.lat,
        site_in.lon,
        request.year,
        location_type=assumption.location_type,
        aadt=assumption.aadt,
    )
    raw_sessions = max(0.0, location_result["charging_sessions_per_day"] * raw_factor)

    station = StationSpec(
        guns=assumption.guns,
        total_site_kw=assumption.total_site_kw,
        max_kw_per_gun=assumption.max_kw_per_gun,
    )
    readiness = SiteReadiness(
        station_format=assumption.station_format,
        visibility_from_road=assumption.visibility_from_road,
        access_ease=assumption.access_ease,
        parking_capacity=assumption.parking_capacity,
        roadside_frontage=assumption.roadside_frontage,
        signage_quality=assumption.signage_quality,
        tenant_strength=assumption.tenant_strength,
        inside_parking_structure=assumption.inside_parking_structure,
    )
    competitors = [
        Competitor(
            name=c.name,
            distance_km=c.distance_km,
            guns=c.guns,
            max_kw=c.max_kw,
            brand_score=c.brand_score,
            price_score=c.price_score,
            access_score=c.access_score,
            visibility_score=c.visibility_score,
            same_corridor=c.same_corridor,
        )
        for c in request.competitors
    ]
    case = SiteDemandCase(
        name=site_in.name,
        raw_daily_sessions=raw_sessions,
        station=station,
        readiness=readiness,
        competitors=competitors,
        opening_age_days=assumption.opening_age_days,
        avg_kwh_per_session=assumption.avg_kwh_per_session,
        price_per_kwh=assumption.price_per_kwh,
    )
    capture_result = CompetitiveCaptureModel().estimate(case)
    queue_station_type = _station_type_for_queue(
        location_result["location_type"], assumption.station_format
    )
    charger_kw = max(1.0, capture_result["effective_kw_at_expected_load"])
    queue_result = analyze_station(
        daily_sessions=capture_result["captured_daily_sessions"],
        station_type=queue_station_type,
        avg_kwh=assumption.avg_kwh_per_session,
        charger_kw=charger_kw,
        installed_plugs=assumption.guns,
    )
    installed = queue_result.get("installed_at_peak", {})
    installed_util = installed.get("utilization", 0)
    utilization_pct = 999.0 if installed_util == float("inf") else round(installed_util * 100, 1)
    charger_recommendation = recommend_station_spec(
        capture_result["captured_daily_sessions"],
        avg_kwh_per_session=assumption.avg_kwh_per_session,
        preferred_ports=assumption.guns,
    )

    return {
        "scenario": scenario_label or request.scenario,
        "year": request.year,
        "site": _dump_model(site_in),
        "location_estimate": location_result,
        "site_capture": capture_result,
        "charger_recommendation": charger_recommendation,
        "queue": queue_result,
        "summary": {
            "sessions_per_day": capture_result["captured_daily_sessions"],
            "daily_kwh": capture_result["daily_kwh"],
            "daily_revenue": capture_result["daily_revenue"],
            "capture_share": capture_result["competitive_capture_share"],
            "readiness_multiplier": capture_result["readiness_multiplier"],
            "recommended_plugs": queue_result["recommended_plugs"],
            "installed_plugs": assumption.guns,
            "recommended_architecture": charger_recommendation["architecture"],
            "recommended_total_site_kw": charger_recommendation["total_site_kw"],
            "recommended_cabinet_count": charger_recommendation["cabinet_count"],
            "recommended_cabinet_kw": charger_recommendation["cabinet_kw"],
            "kwh_per_port_day": charger_recommendation["kwh_per_port_day"],
            "sessions_per_port_day": charger_recommendation["sessions_per_port_day"],
            "peak_hour": queue_result["peak_hour"],
            "peak_hour_arrivals": queue_result["peak_hour_arrivals"],
            "installed_utilization_pct": utilization_pct,
        },
    }


def _scenario_band(request: SiteAnalysisRequest) -> dict[str, dict[str, Any]]:
    factors = {"conservative": 0.75, "base": 1.0, "upside": 1.25}
    band = {}
    for label, factor in factors.items():
        computed = _compute_site_analysis(request, raw_factor=factor, scenario_label=label)
        band[label] = computed["summary"]
    return band


def _store_analysis(request: SiteAnalysisRequest, result: dict[str, Any]) -> int:
    result = _json_safe(result)
    site_data = _dump_model(request.site)
    assumption_data = _dump_model(request.assumptions)
    input_snapshot = {
        "site": site_data,
        "assumptions": assumption_data,
        "competitors": [_dump_model(c) for c in request.competitors],
        "year": request.year,
        "scenario": request.scenario,
    }

    with session_scope() as session:
        site = CandidateSite(**site_data)
        session.add(site)
        session.flush()

        session.add(SiteAssumption(site_id=site.id, **assumption_data))
        for competitor in request.competitors:
            session.add(CompetitorRecord(site_id=site.id, **_dump_model(competitor)))

        run = AnalysisRun(
            site_id=site.id,
            year=request.year,
            scenario=request.scenario,
            inputs_snapshot_json=json.dumps(input_snapshot, ensure_ascii=False, allow_nan=False),
        )
        session.add(run)
        session.flush()

        summary = result["summary"]
        session.add(
            AnalysisResult(
                run_id=run.id,
                result_json=json.dumps(result, ensure_ascii=False, allow_nan=False),
                sessions_per_day=summary["sessions_per_day"],
                daily_kwh=summary["daily_kwh"],
                daily_revenue=summary["daily_revenue"],
                capture_share=summary["capture_share"],
                readiness_multiplier=summary["readiness_multiplier"],
                recommended_plugs=summary["recommended_plugs"],
                peak_hour=summary["peak_hour"],
                utilization_pct=summary["installed_utilization_pct"],
            )
        )
        return run.id


def _load_report(run_id: int) -> tuple[AnalysisRun, dict[str, Any]]:
    with session_scope() as session:
        run = session.get(AnalysisRun, run_id)
        if run is None or run.result is None:
            raise HTTPException(status_code=404, detail="Analysis report not found")
        result = json.loads(run.result.result_json)
        session.expunge(run)
        return run, result


@app.get("/api/landmarks")
def list_landmarks():
    """Return all predefined landmarks."""
    return [{"id": lid, **meta} for lid, meta in LANDMARK_DB.items()]


@app.get("/api/landmarks/{location_id}")
def estimate_landmark(location_id: str, year: int = Query(2035, ge=2025, le=2050)):
    """Estimate EV demand at a predefined landmark."""
    return model.estimate_from_db(location_id, year)


@app.post("/api/estimate")
def estimate_location(req: EstimateRequest):
    """Estimate EV demand at an arbitrary lat/lon."""
    return model.estimate(req.lat, req.lon, req.year, req.location_type, req.aadt)


@app.get("/api/charging-demand/basis")
def charging_demand_basis(province: str = Query(..., min_length=1, max_length=120)):
    """Expose observed fleet provenance and missing pilot inputs, not a forecast."""
    return {**charging_basis_status(province),
            "site_demand_preview": {"endpoint": "/api/charging-demand/site-preview",
                                    **site_reference_status(province)}}


@app.get("/api/charging-demand/site-reference")
def charging_site_reference(province: str = Query(..., min_length=1, max_length=120)):
    return site_reference_status(province)


@app.post("/api/charging-demand/site-preview")
def charging_site_preview(req: SiteDemandPreviewRequest):
    """Conditional site estimates using observed energy and explicit choice assumptions."""
    try:
        values = _dump_model(req)
        values["station"] = ProposedStation(**values["station"])
        from .traffic_preview import traffic_preview, with_wait
        from .charging_profiles import profile_for_province
        airport_overlap = values.pop("airport_overlap")
        fallback = values.pop("allow_traffic_scenario")
        tourism = values.pop("tourism")
        groups = values.pop("road_groups")
        direct = values.pop("direct_visits")
        pin_traffic = values.pop("pin_traffic")
        radius = values.pop("venue_radius_m")
        hotel = values.pop("hotel_scenario")
        area = None
        if hotel is not None and (radius is None or direct is not None):
            raise ValueError("Select a radius and disable manual direct visits")
        if radius is not None:
            from .constants import canonical_province_name
            from .venue_screen import screen, hotel_attempts
            if canonical_province_name(req.province) != "พะเยา" or not fallback:
                raise ValueError("Venue screening requires Phayao traffic mode")
            area = screen(req.lat, req.lon, radius)
            if hotel is not None:
                if not area["known_hotels"]:
                    raise ValueError("No room data in radius")
                direct = hotel_attempts(area, hotel)
                area["hotel_scenario"] = hotel
        if direct is not None:
            if not (fallback and groups):
                raise ValueError("Direct visits require traffic scenarios and road groups")
            if direct["already_in_road_or_tourism"] > direct["attempts_per_day"]:
                raise ValueError("Overlap cannot exceed direct attempts")
        weights = values.pop("competitor_weights")
        mode = values.pop("rival_distance")
        market = values.pop("market")
        if fallback and not (profile_for_province(req.province) or {}).get("site_demand_reference"):
            # A complete road snapshot can replace straight-line competition for
            # the market preview. Explicit distance experiments take precedence.
            if market is not None and not groups and req.year == 2026 and "rival_distance" not in req.model_fields_set:
                mode = "auto"
            result = traffic_preview(**values, competitor_weights=weights, rival_distance=mode, groups=groups,
                                     direct=direct, pin_traffic=pin_traffic)
        else:
            if pin_traffic is not None:
                raise ValueError("Pin counts require traffic mode without a sales reference")
            if direct is not None:
                raise ValueError("Direct visits cannot be added to observed sales")
            if weights or mode != "straight":
                raise ValueError("Competitor scenarios require the traffic model")
            try:
                result = preview_site_demand(**values)
            except ValueError as exc:
                from .airport_demand import nearby
                if (not fallback or str(exc) != "Candidate is outside the audited activity support"
                        or not any(nearby(req.lat, req.lon))):
                    raise
                result = traffic_preview(**values, groups=groups)
            if groups and result["method"] != "traffic_scenario":
                result["segments_unavailable"] = "observed_reference"
        from .airport_demand import apply_airport
        result = apply_airport(result, values, airport_overlap, weights)
        if fallback:
            from .tourism import apply_mix
            from .site_segments import split_served
            if area is not None:
                result["assumptions"]["venue_screen"] = area
            if result.get("method") == "traffic_scenario":
                from .traffic_evidence import mix_with_evidence
                result = mix_with_evidence(result, values, tourism, groups)
            else:
                result = apply_mix(result, values, tourism)
            result = with_wait(split_served(result, tourism), values["station"])
            if market is not None and req.year == 2026:
                from .market import market_preview
                return market_preview(result, values, market)
        return result
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/charging-demand/route-evidence")
def charging_route_evidence(province: str = Query(..., min_length=1, max_length=120)):
    result = route_evidence_catalog(province)
    if result is None:
        raise HTTPException(status_code=404, detail="No province-scoped road route evidence")
    return result


@app.post("/api/charging-demand/evidence-preview")
def charging_evidence_preview(req: EvidenceRoutePreviewRequest):
    try:
        return normalized_route_preview(**_dump_model(req))
    except (ValueError, OverflowError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/charging-demand/preview")
def charging_demand_preview(req: ChargingEnergyPreviewRequest):
    """Evaluate explicit assumptions without publishing or changing the heatmap."""
    fleet = observed_bev_fleet(req.province)
    if fleet is None:
        raise HTTPException(status_code=422, detail="No observed DLT passenger-car BEV fleet for this province")
    try:
        cohorts = []
        session_energy = resolve_dc_session_energy(req.province, req.average_dc_session_kwh)
        for item in req.cohorts:
            values = _dump_model(item)
            for window in ("home", "work", "public_ac"):
                values[window] = ChargingWindow(**values[window])
            cohorts.append(TravelCohort(**values))
        budget = calculate_daily_energy_budget(
            bev_fleet=fleet["bev"], cohorts=cohorts,
            average_dc_session_kwh=session_energy["average_session_kwh"],
            dc_vehicle_efficiency=req.dc_vehicle_efficiency,
            dc_station_efficiency=req.dc_station_efficiency,
        )
    except (ValueError, OverflowError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {
        "status": "assumption_preview_not_calibrated",
        "observed_fleet": fleet,
        "energy_budget": budget,
        "session_energy_basis": session_energy,
        "heatmap_changed": False,
        "limitations": [
            "Passenger-car BEVs only; not all EV classes or PHEVs.",
            "DLT snapshot is registration stock, not a forecast or a count of vehicles present.",
            "Behaviour inputs are caller assumptions, not verified local observations.",
            "No site capture, trip/SOC feasibility or external travel has been inferred.",
        ],
    }


@app.post("/api/charging-demand/travel-preview")
def charging_travel_preview(req: TravelSOCPreviewRequest):
    """Simulate explicit itinerary/SOC assumptions without changing production demand."""
    try:
        values = _dump_model(req.vehicle)
        values["dc_bands"] = tuple(DCPowerBand(**band) for band in values["dc_bands"])
        vehicle = VehicleSpec(**values)
        events = []
        for item in req.itinerary:
            values = _dump_model(item)
            if values["charging"] is not None:
                values["charging"] = ChargeOpportunity(**values["charging"])
            events.append(TravelEvent(**values))
        result = simulate_travel_soc(vehicle=vehicle, itinerary=events, days=req.days,
                                     warmup_days=req.warmup_days, trace_limit=req.trace_limit)
    except (ValueError, OverflowError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"province": req.province, "province_role": "context_label_only_no_fleet_scaling", **result}


@app.post("/api/demand-segments")
def demand_segments(req: ClickAnalysisRequest):
    from .demand_segments import preview
    from .place_search import canonical_province
    return preview(click_analysis(req.model_copy(update={"province": canonical_province(req.province)})))


@app.post("/api/click-analysis")
def click_analysis(req: ClickAnalysisRequest):
    """Estimate a clicked map point using POI attraction and competitor penalty fields."""
    return analyze_click_location(
        lat=req.lat,
        lon=req.lon,
        province=req.province,
        year=req.year,
        scenario=req.scenario,
        mode=req.mode,
        avg_kwh_per_session=req.avg_kwh_per_session,
        price_per_kwh=req.price_per_kwh,
        method=req.method,
        resolution_km=req.resolution_km,
    )


@app.get("/api/owner-project/packages")
def owner_packages():
    from .data import load_evhub_sinexcel_prices
    packages = load_evhub_sinexcel_prices()
    return [dict(code=r.package_code, kw=int(r.charger_power_kw), bays=int(r.parking_stalls),
                 investment=int(r.customer_capex_thb))
            for r in packages.itertuples() if str(r.package_code).startswith("INT-")
            and r.customer_capex_thb > 0]


@app.post("/api/owner-project/preview")
def preview_owner_project(point: ClickAnalysisRequest, plan: Plan):
    from .owner_project import content, projection, money
    analysis = click_analysis(point)
    net = None if analysis.get("forecast_available") is False else analysis.get("net_sessions_per_day")
    try:
        values = content(plan, point, net)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    rows, _ = projection(plan)
    return dict(net=net, share=round(float(plan.cars)*100/net, 1) if net else None,
                grid_gross=analysis.get("gross_area_demand_sessions"),
                grid_penalty=analysis.get("competitor_penalty_sessions"),
                grid_flow=analysis.get("aadt_used"),
                revenue=money(rows[0][2]), cash=money(rows[0][3]), payoff=values["payoff"],
                capacity=values["last"][4][0])


@app.post("/api/owner-project.{fmt}")
def owner_project(fmt: str, point: ClickAnalysisRequest, plan: Plan):
    types = {"pdf": "application/pdf",
             "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}
    if fmt not in types:
        raise HTTPException(404, "Unknown format")
    analysis = click_analysis(point)
    net = None if analysis.get("forecast_available") is False else analysis.get("net_sessions_per_day")
    try:
        data = render_plan(plan, point, net, fmt)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return Response(data, media_type=types[fmt], headers={
        "Content-Disposition": f'attachment; filename="Owner-Project.{fmt}"',
        "Cache-Control": "no-store",
    })


@app.post("/api/owner-area-analysis.docx")
def owner_area_analysis_report(req: OwnerAreaAnalysisReportRequest):
    """Generate a Word Area Analysis report directly from a selected map point."""
    if req.end_year < req.start_year:
        raise HTTPException(status_code=400, detail="end_year must be greater than or equal to start_year")
    if req.report_type not in {"owner-area-analysis", "owner-gp-opportunity", "investor-case"}:
        raise HTTPException(status_code=400, detail="Unsupported report_type")

    try:
        output_path = create_owner_area_analysis_report(
            OwnerAreaReportDocRequest(
                report_type=req.report_type,
                site_name=req.site_name,
                province=req.province,
                lat=req.lat,
                lon=req.lon,
                mode=req.mode,
                scenario=req.scenario,
                start_year=req.start_year,
                end_year=req.end_year,
                avg_kwh_per_session=req.avg_kwh_per_session,
                price_per_kwh=req.price_per_kwh,
                electricity_cost_per_kwh=req.electricity_cost_per_kwh,
                cpo_gp_rate=req.cpo_gp_rate,
                annual_o_and_m=req.annual_o_and_m,
                project_capex_ex_vat=req.project_capex_ex_vat,
                perception_factor=req.perception_factor,
                recommended_spec=req.recommended_spec,
                metric_label=req.metric_label,
                metric_value=req.metric_value,
                owner_gp_per_kwh=req.owner_gp_per_kwh,
                note=req.note,
                station_guns=req.station_guns,
                station_total_site_kw=req.station_total_site_kw,
                station_max_kw_per_gun=req.station_max_kw_per_gun,
                option_mode=req.option_mode, comparison_kw=req.comparison_kw,
                use_order_profile=req.use_order_profile,
                use_meta_energy=req.use_meta_energy,
                observed_market_sessions=req.observed_market_sessions, market_rivals=req.market_rivals,
                dwell_minutes=req.dwell_minutes, vehicle_kw=req.vehicle_kw,
                station_operating_hours=req.station_operating_hours,
                station_availability=req.station_availability,
                station_energy_utilization_ceiling=req.station_energy_utilization_ceiling,
            )
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    download_name = output_path.name
    return FileResponse(
        str(output_path),
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        filename=download_name,
    )


@app.post("/api/owner-area-analysis.pdf")
def owner_area_analysis_pdf(req: OwnerAreaAnalysisReportRequest):
    """Generate a PDF Area Analysis report directly from a selected map point."""
    if req.end_year < req.start_year:
        raise HTTPException(status_code=400, detail="end_year must be greater than or equal to start_year")
    if req.report_type not in {"owner-area-analysis", "owner-gp-opportunity", "investor-case"}:
        raise HTTPException(status_code=400, detail="Unsupported report_type")

    try:
        output_path = create_owner_area_analysis_pdf(
            OwnerAreaReportDocRequest(
                report_type=req.report_type,
                site_name=req.site_name,
                province=req.province,
                lat=req.lat,
                lon=req.lon,
                mode=req.mode,
                scenario=req.scenario,
                start_year=req.start_year,
                end_year=req.end_year,
                avg_kwh_per_session=req.avg_kwh_per_session,
                price_per_kwh=req.price_per_kwh,
                electricity_cost_per_kwh=req.electricity_cost_per_kwh,
                cpo_gp_rate=req.cpo_gp_rate,
                annual_o_and_m=req.annual_o_and_m,
                project_capex_ex_vat=req.project_capex_ex_vat,
                perception_factor=req.perception_factor,
                recommended_spec=req.recommended_spec,
                metric_label=req.metric_label,
                metric_value=req.metric_value,
                owner_gp_per_kwh=req.owner_gp_per_kwh,
                note=req.note,
                station_guns=req.station_guns,
                station_total_site_kw=req.station_total_site_kw,
                station_max_kw_per_gun=req.station_max_kw_per_gun,
                option_mode=req.option_mode, comparison_kw=req.comparison_kw,
                use_order_profile=req.use_order_profile,
                use_meta_energy=req.use_meta_energy,
                observed_market_sessions=req.observed_market_sessions, market_rivals=req.market_rivals,
                dwell_minutes=req.dwell_minutes, vehicle_kw=req.vehicle_kw,
                station_operating_hours=req.station_operating_hours,
                station_availability=req.station_availability,
                station_energy_utilization_ceiling=req.station_energy_utilization_ceiling,
            )
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return FileResponse(
        str(output_path),
        media_type="application/pdf",
        filename=output_path.name,
    )


@app.get("/api/highways")
def list_highways(
    province: str = Query("Chiang Mai", min_length=1),
    year_be: int | None = Query(None),
):
    """Return attributable survey counters, without claiming site traffic."""
    from .constants import canonical_province_name

    canonical = canonical_province_name(province)
    try:
        df = load_doh_aadt(year_be=year_be, province=canonical)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    segments = []
    routes = {}
    for _, row in df.iterrows():
        segment = {
            "route": int(row.iloc[0]),
            "section": int(row.iloc[1]),
            "name": row.iloc[2],
            "km": row.iloc[3],
            "aadt": int(row.iloc[14]),
            "year_be": df.attrs.get("source_year_be"),
            "lat": None, "lon": None,
            "coordinate_status": "route_control_chainage_only",
        }
        segments.append(segment)
        route = segment["route"]
        if route not in routes or segment["aadt"] > routes[route]["aadt"]:
            routes[route] = {key: segment[key] for key in ("name", "aadt", "km")}
    return {"province": canonical, "segments": segments, "routes": routes,
            "source": {"agency": "Department of Highways", "year_be": df.attrs.get("source_year_be"),
                       "file": df.attrs.get("source_file"), "unit": "vehicles_per_day_aadt"},
            "routes_semantics": "maximum_survey_counter_per_route_not_site_traffic",
            "site_traffic_assignment_available": False,
            "warnings": ["Survey counters are located by route, control section and chainage; no lat/lon inferred.",
                         "AADT is not real-time traffic, directional access, EV-only traffic or charging customers."]}


@app.get("/api/place-search/config")
def place_search_config():
    # This opt-in key is intentionally public and must be restricted by domain.
    key = os.getenv("TH_EVI_MAPTILER_PUBLIC_KEY", "").strip()
    return {"external": {"provider": "maptiler", "public_key": key} if key else None}


@app.get("/api/place-search")
def place_search(q: str = Query(..., min_length=2, max_length=160),
                 province: str = Query("", max_length=120), limit: int = Query(8, ge=1, le=10)):
    from .place_search import search_places
    return search_places(q.strip(), province, limit)


@app.get("/api/pois")
def list_map_pois(province: str = Query("Chiang Mai", min_length=1), sales: bool = False):
    """Demand anchors plus display-only business listings."""
    points = []
    rows = map_pois(province)
    for row in (overlay(rows, province, "poi") if sales else rows):
        try:
            lat, lon = float(row["lat"]), float(row["lon"])
        except (KeyError, TypeError, ValueError):
            continue
        if not (math.isfinite(lat) and math.isfinite(lon) and 5 <= lat <= 21 and 97 <= lon <= 106):
            continue
        points.append({
            "poi_id": row.get("poi_id"), "name": row.get("name") or row.get("poi_id") or "POI",
            "lat": lat, "lon": lon, "category": row.get("category"),
            "business_group": business_group(row), "district": row.get("district"),
            **({key: row.get(key) for key in (*LEAD_FIELDS, "address", "phone")}
               if row.get("shore_m") is not None else {}),
            **({"phone": row["phone"]} if sales and row.get("phone") else {}),
            "verification_status": row.get("verification_status"),
            "source_url": row.get("source_url"),
        })
    return {"province": province, "business_groups": LABELS, "pois": _json_safe(points), "poi_count": len(points)}


@app.get("/api/chargers")
def list_chargers(province: str = Query("Chiang Mai", min_length=1), sales: bool = False):
    """Return existing charger competitors for the selected province."""
    rows = spatial_module.load_competitors_for_province(province)
    from .area_engine import use_pilot
    from .competition import competitor_evidence
    pilot = use_pilot(province)
    if sales:
        rows = overlay(rows, province, "station")
    reviewed_lamphun = spatial_module._slug_for_province(province) == "lamphun"
    stations = []
    for row in rows:
        lat = row.get("lat")
        lon = row.get("lon")
        if lat in (None, "") or lon in (None, ""):
            continue
        stations.append({
            "station_id": row.get("station_id"),
            "name": row.get("name") or row.get("station_id") or "Competitor",
            "operator": row.get("operator"),
            "network": row.get("network"),
            "lat": lat,
            "lon": lon,
            "capacity": row.get("plug_count") or row.get("gun_count") or row.get("capacity"),
            "max_kw": row.get("max_kw"),
            "verification_status": row.get("verification_status"),
            "confidence": row.get("confidence"),
        })
        if sales and row.get("source_url"):
            stations[-1]["source_url"] = row["source_url"]
        if sales and row.get("network") == "PEA VOLTA" and "new" in row:
            stations[-1]["charging_type"] = row["charging_type"]
        elif pilot or reviewed_lamphun or spatial_module._slug_for_province(province) == "phayao" or (sales and spatial_module._slug_for_province(province)=="chiang_rai" and row.get("power_summary")):
            evidence = competitor_evidence(row)
            stations[-1].update({key: evidence[key] for key in (
                "max_kw", "guns", "total_site_kw", "access_scope", "charging_type", "power_evidence", "direct_dc_eligible", "source_url",
                "compatible_guns", "price_per_kwh", "reviewed_on", "opening_hours", "review_note",
            )})
            stations[-1]["capacity"] = evidence["guns"]
    return {"province": province, "stations": _json_safe(stations), "station_count": len(stations)}


@app.get("/api/population")
def population():
    """Return Chiang Mai district population data."""
    df = get_chiang_mai_district_population()
    return {"districts": df.to_dict(orient="records")}


@app.get("/api/health/db")
def database_health():
    """Return database connectivity status without exposing credentials."""
    configured_env = next(
        (
            name
            for name in ("TH_EVI_DB_URL", "DATABASE_URL", "POSTGRES_URL")
            if os.environ.get(name)
        ),
        None,
    )
    db_url = get_database_url()
    backend = "postgres" if db_url.startswith("postgresql+psycopg://") else "sqlite"
    try:
        with session_scope() as session:
            session.execute(text("SELECT 1"))
        return {
            "ok": True,
            "backend": backend,
            "configured_env": configured_env,
            "persistent": backend == "postgres",
        }
    except Exception as exc:
        return JSONResponse(
            status_code=503,
            content={
                "ok": False,
                "backend": backend,
                "configured_env": configured_env,
                "persistent": False,
                "error_type": type(exc).__name__,
                "error": str(exc),
                "hint": "Set TH_EVI_DB_URL, DATABASE_URL, or POSTGRES_URL to a managed Postgres connection string for production.",
            },
        )


@app.get("/api/heatmap/coverage")
def heatmap_coverage():
    """Return only known gaps. A failed check must not mark a province missing."""
    try:
        with session_scope() as session:
            return {"missing": heatmap_module.missing_heatmap_provinces(session)}
    except Exception as exc:
        logger.warning("Heat map coverage unavailable (%s)", type(exc).__name__)
        raise HTTPException(503, detail="ตรวจสอบสถานะ Heat Map ไม่สำเร็จ") from exc


@app.get("/api/heatmap/data-status")
def heatmap_data_status(province: str = Query("Chiang Mai", min_length=1)):
    """Show whether a province is currently running from verified DB reference data."""
    slug = spatial_module._slug_for_province(province)
    if not slug:
        raise HTTPException(status_code=404, detail="Province is not configured for Heat Map data status.")
    try:
        with session_scope() as session:
            release = (
                session.query(ReferenceDatasetRelease)
                .filter_by(province_slug=slug)
                .order_by(ReferenceDatasetRelease.created_at.desc(), ReferenceDatasetRelease.id.desc())
                .first()
            )
            return {
                "province": spatial_module.SLUG_TO_CANONICAL_PROVINCE.get(slug, province),
                "province_slug": slug,
                "runtime_source": "database" if spatial_module._has_published_database_release(province) else "csv_fallback",
                "release": {
                    "dataset_version": release.dataset_version,
                    "status": release.status,
                    "parity_passed": release.parity_passed,
                    "published_at": release.published_at.isoformat() if release.published_at else None,
                }
                if release
                else None,
            }
    except Exception as exc:
        return JSONResponse(
            status_code=503,
            content={"detail": "Reference data status is unavailable.", "error_type": type(exc).__name__},
        )


@app.get("/api/reference/meta")
def reference_meta():
    return {
        "layers": {
            key: {
                "label_th": value["label_th"],
                "natural_key": value["natural_key"],
                "list_fields": value["list_fields"],
                "form_fields": value["form_fields"],
                "defaults": value["defaults"],
            }
            for key, value in REFERENCE_LAYER_CONFIG.items()
        }
    }


@app.get("/api/reference/releases")
def list_reference_releases(
    province: str = Query(..., min_length=1),
    x_th_evi_admin_token: str | None = Header(None),
):
    _require_reference_admin_access(x_th_evi_admin_token)
    slug = _reference_release_slug(province)
    with session_scope() as session:
        releases = (
            session.query(ReferenceDatasetRelease)
            .filter_by(province_slug=slug)
            .order_by(ReferenceDatasetRelease.created_at.desc(), ReferenceDatasetRelease.id.desc())
            .limit(12)
            .all()
        )
        published = (
            session.query(ReferenceDatasetRelease)
            .filter_by(province_slug=slug, status="published", parity_passed=True)
            .order_by(ReferenceDatasetRelease.published_at.desc(), ReferenceDatasetRelease.id.desc())
            .first()
        )
        return {
            "province": spatial_module.SLUG_TO_CANONICAL_PROVINCE.get(slug, province),
            "province_slug": slug,
            "runtime_source": "database" if published else "csv_fallback",
            "active_release": serialize_release(published) if published else None,
            "releases": [serialize_release(release) for release in releases],
        }


@app.post("/api/reference/releases/sync")
def sync_reference_release(
    req: ReferenceReleaseRequest,
    x_th_evi_admin_token: str | None = Header(None),
):
    _require_reference_admin_access(x_th_evi_admin_token)
    slug = _reference_release_slug(req.province)
    try:
        with session_scope() as session:
            result = sync_province_reference(
                session,
                slug,
                publish=req.publish,
                actor=req.actor,
                runtime_safe=bool(os.getenv("VERCEL")),
            )
            release = session.get(ReferenceDatasetRelease, result["release_id"])
            response = {
                **result,
                "release": serialize_release(release) if release else None,
            }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Reference release sync failed for %s", slug)
        print(f"Reference release sync failed for {slug}: {type(exc).__name__}: {str(exc)[:500]}")
        raise HTTPException(status_code=500, detail="Reference release sync failed. Check server logs.") from exc
    _clear_reference_caches()
    return _json_safe(response)


@app.get("/api/reference/{layer}")
def list_reference_records(
    layer: str,
    province: str | None = Query(None),
    active_state: str = Query("all", pattern="^(all|active|inactive)$"),
    q: str | None = Query(None),
    limit: int = Query(200, ge=1, le=1000),
):
    config = _reference_config(layer)
    model_cls = config["model"]
    province_field = getattr(model_cls, config["province_field"])
    natural_key_field = getattr(model_cls, config["natural_key"])
    with session_scope() as session:
        query = session.query(model_cls)
        if province:
            query = query.filter(province_field == province)
        if hasattr(model_cls, "active"):
            if active_state == "active":
                query = query.filter(model_cls.active.is_(True))
            elif active_state == "inactive":
                query = query.filter(model_cls.active.is_(False))
        if q:
            search = f"%{q.strip()}%"
            filters = []
            for field_name in (config["natural_key"], "name", "district_name", "category", "network", "operator"):
                if hasattr(model_cls, field_name):
                    filters.append(getattr(model_cls, field_name).ilike(search))
            if filters:
                query = query.filter(or_(*filters))
        rows = query.order_by(province_field.asc(), natural_key_field.asc()).limit(limit).all()
        return {"items": [_serialize_reference_row(layer, row) for row in rows], "count": len(rows)}


@app.get("/api/reference/{layer}/{record_id}")
def get_reference_record(layer: str, record_id: int):
    config = _reference_config(layer)
    model_cls = config["model"]
    with session_scope() as session:
        row = session.get(model_cls, record_id)
        if row is None:
            raise HTTPException(status_code=404, detail="Reference record not found")
        return _serialize_reference_row(layer, row)


@app.post("/api/reference/{layer}")
def create_reference_record(
    layer: str,
    req: ReferenceRecordRequest,
    x_th_evi_admin_token: str | None = Header(None),
):
    _require_reference_admin_access(x_th_evi_admin_token)
    config = _reference_config(layer)
    model_cls = config["model"]
    payload = dict(config.get("defaults", {}))
    payload.update(req.values or {})
    payload.setdefault("updated_by", "local_admin")
    obj = model_cls()
    _assign_reference_values(config, obj, payload)
    with session_scope() as session:
        session.add(obj)
        session.flush()
        session.refresh(obj)
        saved = _serialize_reference_row(layer, obj)
    _clear_reference_caches()
    return saved


@app.put("/api/reference/{layer}/{record_id}")
def update_reference_record(
    layer: str,
    record_id: int,
    req: ReferenceRecordRequest,
    x_th_evi_admin_token: str | None = Header(None),
):
    _require_reference_admin_access(x_th_evi_admin_token)
    config = _reference_config(layer)
    model_cls = config["model"]
    with session_scope() as session:
        obj = session.get(model_cls, record_id)
        if obj is None:
            raise HTTPException(status_code=404, detail="Reference record not found")
        payload = dict(req.values or {})
        payload.setdefault("updated_by", "local_admin")
        _assign_reference_values(config, obj, payload)
        session.flush()
        session.refresh(obj)
        saved = _serialize_reference_row(layer, obj)
    _clear_reference_caches()
    return saved


@app.post("/api/reference/{layer}/{record_id}/duplicate")
def duplicate_reference_record(
    layer: str,
    record_id: int,
    x_th_evi_admin_token: str | None = Header(None),
):
    _require_reference_admin_access(x_th_evi_admin_token)
    config = _reference_config(layer)
    model_cls = config["model"]
    with session_scope() as session:
        source = session.get(model_cls, record_id)
        if source is None:
            raise HTTPException(status_code=404, detail="Reference record not found")
        payload = _duplicate_reference_values(config, source)
        clone = model_cls()
        _assign_reference_values(config, clone, payload)
        session.add(clone)
        session.flush()
        session.refresh(clone)
        saved = _serialize_reference_row(layer, clone)
    _clear_reference_caches()
    return saved


@app.delete("/api/reference/{layer}/{record_id}")
def delete_reference_record(
    layer: str,
    record_id: int,
    x_th_evi_admin_token: str | None = Header(None),
):
    _require_reference_admin_access(x_th_evi_admin_token)
    config = _reference_config(layer)
    model_cls = config["model"]
    with session_scope() as session:
        row = session.get(model_cls, record_id)
        if row is None:
            raise HTTPException(status_code=404, detail="Reference record not found")
        deleted = {
            "id": row.id,
            "natural_key": getattr(row, config["natural_key"], None),
            "name": _reference_display_name(row),
        }
        if hasattr(row, "active"):
            row.active = False
            if hasattr(row, "updated_by"):
                row.updated_by = "local_admin"
            session.flush()
            session.refresh(row)
            deactivated = _serialize_reference_row(layer, row)
        else:
            session.delete(row)
            deactivated = None
    _clear_reference_caches()
    if deactivated is not None:
        return {"deactivated": deactivated}
    return {"deleted": deleted}


@app.get("/api/scenario")
def scenario(year: int = Query(2035, ge=2025, le=2050)):
    """Return comprehensive scenario: all landmarks + summary."""
    results = []
    total_daily_kwh = 0
    total_ev_visits = 0
    for lid in LANDMARK_DB:
        result = model.estimate_from_db(lid, year)
        results.append(result)
        total_daily_kwh += result.get("daily_kwh", 0)
        total_ev_visits += result.get("daily_ev_visits", 0)
    return {
        "year": year,
        "province": "เชียงใหม่",
        "landmarks": results,
        "summary": {
            "total_daily_kwh": round(total_daily_kwh, 1),
            "total_ev_visits": total_ev_visits,
            "landmark_count": len(results),
        },
    }


@app.get("/api/heatmap/chiang-mai")
def chiang_mai_heatmap(
    year: int = Query(2030, ge=2025, le=2050),
    scenario: str = Query("base", pattern="^(conservative|base|upside)$"),
    mode: str = Query("urban", pattern="^(urban|community|district)$"),
    resolution_km: float = Query(1.0, gt=0, le=5),
    method: str = Query("auto", pattern="^(auto|pilot|legacy)$"),
):
    """Return Chiang Mai area-demand heat-map points."""
    from .area_engine import heatmap_transport
    try:
        return heatmap_transport(generate_chiang_mai_heatmap(
            year=year,
            scenario=scenario,
            mode=mode,
            resolution_km=resolution_km,
            method=method,
        ))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/heatmap")
def province_heatmap(
    province: str = Query(..., min_length=1),
    year: int = Query(2030, ge=2025, le=2050),
    scenario: str = Query("base", pattern="^(conservative|base|upside)$"),
    mode: str = Query("urban", pattern="^(urban|community|district)$"),
    resolution_km: float = Query(1.0, gt=0, le=5),
    method: str = Query("auto", pattern="^(auto|pilot|legacy)$"),
):
    """Return province heat-map points clipped to urban activity fields."""
    try:
        from .area_engine import heatmap_transport
        from .tourism import catchments
        surface = heatmap_transport(generate_province_heatmap(
            province=province,
            year=year,
            scenario=scenario,
            mode=mode,
            resolution_km=resolution_km,
            method=method,
        ))
        from .visitor_area import map_sites
        return {**surface, "tourism_sites": map_sites(province, catchments(province))}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/station")
def station_forecast(
    year: int = Query(2030, ge=2025, le=2040),
    scenario: str = Query("base", pattern="^(low|base|best)$"),
    stalls: int = Query(12, ge=1, le=50),
):
    """Forecast daily demand at a charging station using fleet-based model."""
    sm = StationDemandModel(province="เชียงใหม่")
    return sm.estimate(year=year, scenario=scenario, stalls=stalls)


@app.post("/api/site-analysis")
def create_site_analysis(req: SiteAnalysisRequest):
    """Create a candidate site analysis, persist it, and return the report payload."""
    factors = {"conservative": 0.75, "base": 1.0, "upside": 1.25}
    result = _compute_site_analysis(req, raw_factor=factors[req.scenario])
    result["scenario_band"] = _scenario_band(req)
    run_id = _store_analysis(req, result)
    result["run_id"] = run_id
    result["report_url"] = f"/reports/{run_id}"
    return _json_safe(result)


@app.get("/api/planning-shortlist")
def list_planning_shortlist(province: str | None = None):
    """Return shared planning shortlist entries for team screening."""
    with session_scope() as session:
        query = (
            session.query(CandidateSite)
            .filter(CandidateSite.source == "planning_shortlist")
            .filter(CandidateSite.active.is_(True))
        )
        if province:
            query = query.filter(CandidateSite.province == province)
        sites = query.order_by(CandidateSite.created_at.desc()).all()
        return {"sites": [_serialize_planning_site(site) for site in sites]}


@app.post("/api/planning-shortlist")
def create_planning_shortlist_entry(req: PlanningShortlistRequest):
    return save_planning_batch([req])["results"][0]


@app.post("/api/planning-shortlist/batch")
def save_planning_batch(points: list[PlanningShortlistRequest]):
    if not 1 <= len(points) <= 20:
        raise HTTPException(422, "ส่งได้ครั้งละ 1 ถึง 20 จุด")
    with session_scope() as session:
        # Serialize the duplicate check and insert across single and batch writers.
        if session.get_bind().dialect.name == "sqlite":
            session.execute(text("BEGIN IMMEDIATE"))
        elif session.get_bind().dialect.name == "postgresql":
            session.execute(text("SELECT pg_advisory_xact_lock(73102415)"))
        return {"results": [_save_team_point(session, point) for point in points]}


@app.patch("/api/planning-shortlist/{site_id}")
def update_team_survey(site_id: int, req: SurveyUpdate):
    with session_scope() as session:
        site = session.query(CandidateSite).filter_by(
            id=site_id, source="planning_shortlist", active=True
        ).first()
        if not site:
            raise HTTPException(404, "ไม่พบจุดที่ทีมติดตาม")
        if req.name is not None:
            site.name = req.name
        if req.survey_result is not None:
            site.survey_result = req.survey_result or None
        if req.assigned_to is not None:
            site.assigned_to = req.assigned_to or None
        if req.status is not None:
            site.status = req.status
        return {"site": _serialize_planning_site(site)}


def _save_team_point(session, req: PlanningShortlistRequest):
    key = _planning_key(req.province, req.lat, req.lon)
    existing = (
        session.query(CandidateSite)
        .filter(CandidateSite.source == "planning_shortlist")
        .filter(CandidateSite.active.is_(True))
        .filter(CandidateSite.planning_key == key)
        .first()
    )
    if existing:
        return {
            "saved": False,
            "duplicate": True,
            "message": f"จุดนี้ถูกบันทึกไว้แล้วโดย {existing.created_by or 'ทีมงาน'}",
            "site": _serialize_planning_site(existing),
        }

    label = (req.site_name or "").strip() or f"Heat Map point {req.lat:.4f}, {req.lon:.4f}"
    summary_bits: list[str] = []
    if req.recommendation_spec:
        summary_bits.append(f"Spec แนะนำ: {req.recommendation_spec}")
    if req.metric_label and req.metric_value is not None:
        summary_bits.append(f"{req.metric_label}: {req.metric_value:.1f}")
    if req.daily_kwh is not None:
        summary_bits.append(f"kWh/day: {req.daily_kwh:.1f}")
    if req.note:
        summary_bits.append(req.note.strip())
    site = CandidateSite(
        name=label,
        lat=req.lat,
        lon=req.lon,
        province=req.province,
        zone=req.recommendation_spec,
        notes=" | ".join(bit for bit in summary_bits if bit),
        created_by=req.recorded_by.strip(),
        source="planning_shortlist",
        status="shortlisted",
        planning_key=key,
        active=True,
    )
    session.add(site)
    session.flush()
    return {
        "saved": True,
        "duplicate": False,
        "message": "บันทึกรายการทีมแล้ว",
        "site": _serialize_planning_site(site),
    }


@app.get("/api/sites")
def list_candidate_sites():
    """Return saved candidate sites with their latest analysis summary."""
    with session_scope() as session:
        sites = session.query(CandidateSite).order_by(CandidateSite.created_at.desc()).all()
        rows = []
        for site in sites:
            latest_run = max(site.runs, key=lambda r: r.created_at, default=None)
            latest = None
            if latest_run and latest_run.result:
                latest = {
                    "run_id": latest_run.id,
                    "year": latest_run.year,
                    "scenario": latest_run.scenario,
                    "sessions_per_day": latest_run.result.sessions_per_day,
                    "daily_kwh": latest_run.result.daily_kwh,
                    "daily_revenue": latest_run.result.daily_revenue,
                    "recommended_plugs": latest_run.result.recommended_plugs,
                    "created_at": latest_run.created_at.isoformat(),
                }
            rows.append({
                "id": site.id,
                "name": site.name,
                "lat": site.lat,
                "lon": site.lon,
                "province": site.province,
                "district": site.district,
                "zone": site.zone,
                "created_by": site.created_by,
                "source": site.source,
                "status": site.status,
                "planning_key": site.planning_key,
                "active": site.active,
                "created_at": site.created_at.isoformat(),
                "latest": latest,
            })
        return {"sites": rows}


@app.get("/api/reports/{run_id}")
def get_report_json(run_id: int):
    """Return one saved analysis report as JSON."""
    _, result = _load_report(run_id)
    return _json_safe(result)


@app.get("/reports/{run_id}", response_class=HTMLResponse)
def report_page(run_id: int):
    """Human-readable report for one saved analysis run."""
    run, result = _load_report(run_id)
    site = result["site"]
    summary = result["summary"]
    loc = result["location_estimate"]
    cap = result["site_capture"]
    queue = result["queue"]
    band = result.get("scenario_band", {})

    def esc(value: Any) -> str:
        return html.escape(str(value))

    band_rows = "".join(
        "<tr>"
        f"<td>{esc(label.title())}</td>"
        f"<td>{esc(s['sessions_per_day'])}</td>"
        f"<td>{esc(s['daily_kwh'])}</td>"
        f"<td>{esc(s['daily_revenue'])}</td>"
        f"<td>{esc(s['recommended_plugs'])}</td>"
        "</tr>"
        for label, s in band.items()
    )

    return HTMLResponse(f"""
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>TH-EVI Report - {esc(site['name'])}</title>
<style>
body {{ font-family: Segoe UI, Arial, sans-serif; margin: 0; color: #17202a; background: #f6f7f9; }}
main {{ max-width: 1040px; margin: 0 auto; padding: 28px; }}
header {{ background: #102a43; color: white; padding: 28px; border-radius: 8px; }}
h1 {{ margin: 0 0 6px; font-size: 28px; }}
h2 {{ margin: 28px 0 10px; font-size: 18px; }}
.grid {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin-top: 16px; }}
.metric, section {{ background: white; border: 1px solid #dde3ea; border-radius: 8px; padding: 16px; }}
.metric b {{ display: block; font-size: 24px; margin-top: 6px; }}
table {{ width: 100%; border-collapse: collapse; background: white; border-radius: 8px; overflow: hidden; }}
th, td {{ text-align: left; border-bottom: 1px solid #e6ebf0; padding: 10px; }}
th {{ background: #edf2f7; }}
.muted {{ color: #d7e2ee; }}
@media (max-width: 780px) {{ .grid {{ grid-template-columns: 1fr 1fr; }} main {{ padding: 14px; }} }}
</style>
</head>
<body>
<main>
<header>
  <h1>{esc(site['name'])}</h1>
  <div class="muted">Run #{run.id} | Year {run.year} | Scenario {esc(run.scenario)} | {esc(run.created_at.isoformat())}</div>
  <div>Lat/Lon: {esc(site['lat'])}, {esc(site['lon'])}</div>
</header>

<div class="grid">
  <div class="metric">Sessions/day<b>{esc(summary['sessions_per_day'])}</b></div>
  <div class="metric">Energy/day<b>{esc(summary['daily_kwh'])} kWh</b></div>
  <div class="metric">Revenue/day<b>{esc(summary['daily_revenue'])} THB</b></div>
  <div class="metric">Recommended plugs<b>{esc(summary['recommended_plugs'])}</b></div>
</div>

<h2>Scenario Band</h2>
<table>
  <thead><tr><th>Scenario</th><th>Sessions/day</th><th>kWh/day</th><th>THB/day</th><th>Recommended plugs</th></tr></thead>
  <tbody>{band_rows}</tbody>
</table>

<h2>Demand & Site Capture</h2>
<section>
  <p>Area demand uses <b>{esc(loc['location_type'])}</b> with AADT <b>{esc(loc['aadt_used'])}</b>, fleet EV share <b>{esc(loc['fleet_ev_share_pct'])}%</b>, and charge probability <b>{esc(loc['charge_probability_pct'])}%</b>.</p>
  <p>Site readiness multiplier: <b>{esc(cap['readiness_multiplier'])}</b>. Competitive capture share: <b>{esc(cap['competitive_capture_share'])}</b>. Ramp-up factor: <b>{esc(cap['ramp_up_factor'])}</b>. Competitors counted: <b>{esc(cap['competitor_count'])}</b>.</p>
</section>

<h2>Queue & Operations</h2>
<section>
  <p>Peak hour: <b>{esc(queue['peak_hour'])}:00</b> with <b>{esc(queue['peak_hour_arrivals'])}</b> arrivals/hour. Service time is <b>{esc(queue['service_time_min'])}</b> minutes/session at effective charger power <b>{esc(queue['charger_kw'])}</b> kW.</p>
  <p>Installed plugs: <b>{esc(summary['installed_plugs'])}</b>. Installed peak utilization: <b>{esc(summary['installed_utilization_pct'])}%</b>.</p>
</section>
</main>
</body>
</html>
""")


@app.get("/", response_class=HTMLResponse)
def index():
    """Serve the phase-1 planning workspace."""
    planning_path = STATIC_DIR / "planning.html"
    if not planning_path.exists():
        return HTMLResponse("<h1>TH-EVI</h1><p>Frontend not built yet.</p>")
    return FileResponse(str(planning_path))


@app.get("/analyst", response_class=HTMLResponse)
def analyst_page(request: Request):
    page = "analyst.html" if analyst_auth.current(request) else "login.html"
    return FileResponse(HERE / page, headers={"Cache-Control": "private, no-store",
        "X-Frame-Options": "DENY", "Referrer-Policy": "strict-origin-when-cross-origin"})


@app.get("/api/analyst/provinces", dependencies=[Depends(analyst_auth.staff)])
def analyst_provinces():
    return [{"label": thai, "value": name} for thai, name in spatial_module.THAILAND_PROVINCE_PAIRS]


@app.get("/planning", response_class=HTMLResponse)
def planning_page():
    """Serve the phase-1 planning workspace."""
    planning_path = STATIC_DIR / "planning.html"
    if not planning_path.exists():
        return HTMLResponse("<h1>TH-EVI</h1><p>Planning page not built yet.</p>")
    return FileResponse(str(planning_path))


@app.get("/analysis", response_class=HTMLResponse)
def analysis_page():
    """Serve the advanced analysis workspace."""
    index_path = STATIC_DIR / "index.html"
    if not index_path.exists():
        return HTMLResponse("<h1>TH-EVI</h1><p>Analysis page not built yet.</p>")
    return FileResponse(str(index_path))


@app.get("/admin", response_class=HTMLResponse)
def admin_page():
    """Serve the reference data admin page."""
    admin_path = STATIC_DIR / "admin.html"
    if not admin_path.exists():
        return HTMLResponse("<h1>TH-EVI</h1><p>Admin page not built yet.</p>")
    return FileResponse(str(admin_path))


@app.get("/reports/v2/{run_id}", response_class=HTMLResponse)
def location_report_v2(run_id: int):
    """Executive-ready location analysis report."""
    return generate_location_report(run_id)


def main():
    uvicorn.run("th_evi.api:app", host="0.0.0.0", port=8000, reload=True)


if __name__ == "__main__":
    main()
