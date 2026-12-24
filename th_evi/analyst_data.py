"""Analyst map payloads and generation history."""
import time
import logging
from sqlalchemy import LargeBinary, delete
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.dialects.postgresql import insert as pg_insert

from fastapi import Depends, HTTPException, Query
from sqlalchemy import Column, Float, Index, Integer, String, Table, select

from . import analyst_auth as auth
from .area_engine import heatmap_transport
from .heatmap import generate_province_heatmap
from .spatial import THAILAND_PROVINCE_PAIRS

history = Table("analyst_report_history", auth.schema,
    Column("id", Integer, primary_key=True),
    Column("username", String(48), nullable=False),
    Column("created", Integer, nullable=False),
    Column("kind", String(8), nullable=False),
    Column("province", String(80), nullable=False),
    Column("site", String(64), nullable=False),
    Column("lat", Float, nullable=False),
    Column("lon", Float, nullable=False),
    Column("year", Integer, nullable=False),
    Column("grid", Float, nullable=False),
    Index("ix_analyst_person_id", "username", "id"))


def record(user, pin, kind):
    with auth.engine().begin() as db:
        db.execute(history.insert().values(username=user.username, created=int(time.time()),
            kind=kind, province=pin.province, site=pin.site.strip(), lat=pin.lat, lon=pin.lon,
            year=pin.year, grid=float(pin.heatmap.resolution_km) if pin.heatmap else 0.5))


@auth.router.get("/history")
def recent(before: int = Query(0, ge=0), user=Depends(auth.reports)):
    query = select(history)
    if user.role != "admin":
        query = query.where(history.c.username == user.username)
    if before:
        query = query.where(history.c.id < before)
    with auth.engine().connect() as db:
        rows = db.execute(query.order_by(history.c.id.desc()).limit(26)).mappings().all()
    return {"items": rows[:25], "more": len(rows)>25}


def compact(surface):
    data = heatmap_transport(surface)
    fields = ("lat", "lon", "land_polygons", "coverage_fragments", "san_sai_tambon",
              "corridor", "intensity", "display_intensity", "intensity_layers",
              "support_area_km2", "demand_score", "net_opportunity_score", "competition_score")
    result = {k: data[k] for k in ("province","year","mode","scenario","resolution_km",
              "bounds","lat_step_deg","lon_step_deg") if k in data}
    meta = data.get("metadata") or {}
    result["metadata"] = {k:meta[k] for k in ("production_method","density_max_scores") if k in meta}
    result["points"] = [{k:p[k] for k in fields if k in p} for p in data["points"]]
    return result


snapshot = Table("analyst_default_map", auth.schema,
    Column("year", Integer, primary_key=True),
    Column("created", Integer, nullable=False),
    Column("payload", LargeBinary, nullable=False))


def shared_map(year, payload=None):
    try:
        if auth.engine().dialect.name != "postgresql":
            return
        with auth.engine().begin() as db:
            if year is None:
                db.execute(delete(snapshot))
            elif payload is None:
                return db.scalar(select(snapshot.c.payload).where(snapshot.c.year == year,
                    snapshot.c.created > int(time.time())-21600))
            else:
                values = dict(created=int(time.time()), payload=payload)
                db.execute(pg_insert(snapshot).values(year=year, **values)
                    .on_conflict_do_update(index_elements=["year"], set_=values))
    except SQLAlchemyError:
        logging.getLogger(__name__).warning("Default heatmap cache unavailable")


# The same public data as /api/heatmap, without POI details or staff information.
def map_payload(province: str, year: int, resolution_km: float):
    if (province not in dict(THAILAND_PROVINCE_PAIRS).values()
            or resolution_km not in (1, .5, .25) or not 2025 <= year <= 2050):
        raise HTTPException(422)
    headers = {"Cache-Control": "public, max-age=300",
               "Vercel-CDN-Cache-Control": "public, s-maxage=900, stale-while-revalidate=300"}
    default = province == "Chiang Mai" and resolution_km == 1 and year == time.gmtime(time.time()+25200).tm_year
    if default:
        cached = shared_map(year)
        if cached:
            from fastapi import Response
            return Response(cached, media_type="application/json", headers=headers)
    try:
        surface = generate_province_heatmap(province=province, year=year, scenario="base",
            mode="urban", resolution_km=resolution_km, method="auto")
    except ValueError as error:
        raise HTTPException(422, "ข้อมูลไม่เพียงพอ") from error
    from fastapi.responses import JSONResponse
    response = JSONResponse(compact(surface), headers=headers)
    if default:
        shared_map(year, response.body)
    return response
