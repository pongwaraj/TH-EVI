"""Analyst map payloads and generation history."""
import time
import json
from sqlalchemy import JSON, ForeignKey, UniqueConstraint
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from fastapi import Response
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


# Additive tables: older history rows remain readable without a fabricated file.
series = Table("analyst_report_series", auth.schema,
    Column("key", String(1024), primary_key=True),
    Column("latest", Integer, nullable=False))

archive = Table("analyst_report_archive", auth.schema,
    Column("report_id", ForeignKey(history.c.id), primary_key=True),
    Column("series", String(1024), nullable=False),
    Column("version", Integer, nullable=False),
    Column("snapshot", JSON, nullable=False),
    Column("content", LargeBinary, nullable=False),
    UniqueConstraint("series", "version"))


def report_snapshot(report, kind):
    pin = report.pin
    data = pin.model_dump(mode="json", exclude={"competition_map", "heatmap"})
    data["layer"] = pin.heatmap.layer if pin.heatmap else None
    data["resolution_km"] = float(pin.heatmap.resolution_km) if pin.heatmap else None
    plan = report.proposal
    from .analyst_forecast import screen
    values, _, confidence = screen(report)
    data.update(targets=[str(x) for x in values], basis=plan.basis, confidence=confidence,
                station=plan.description, conclusion=plan.conclusion, reason=plan.reason)
    if kind == "invest":
        from .analyst_investment import summary
        data["investment"] = summary(pin, plan)
    return data


def record(user, pin, kind, content=None, report=None):
    data = report_snapshot(report, kind) if content is not None else None
    with auth.engine().begin() as db:
        pid = getattr(pin, "archive_project", None)
        if pid:
            from .analyst_projects import find
            project = find(db, user, pid)
            if data is not None:
                data["project_revision"] = project.revision
        ident = db.execute(history.insert().values(username=user.username, created=int(time.time()),
            kind=kind, province=pin.province, site=pin.site.strip(), lat=pin.lat, lon=pin.lon,
            year=pin.year, grid=float(pin.heatmap.resolution_km) if pin.heatmap else 0.5)).inserted_primary_key[0]
        if data is None:
            return
        group = [kind, pid] if pid else [kind, user.username, pin.province, pin.site.strip().casefold(),
                                        round(pin.lat, 6), round(pin.lon, 6)]
        key = json.dumps(group, ensure_ascii=False, separators=(",", ":"))
        insert = sqlite_insert if db.dialect.name == "sqlite" else pg_insert
        version = db.scalar(insert(series).values(key=key, latest=1).on_conflict_do_update(
            index_elements=[series.c.key], set_={"latest":series.c.latest+1}).returning(series.c.latest))
        db.execute(archive.insert().values(report_id=ident, series=key, version=version,
                                          snapshot=data, content=content))
        return version


@auth.router.get("/history/{rid}/file")
def original(rid: int, preview: bool = False, user=Depends(auth.reports)):
    query = select(history.c.kind, archive.c.version, archive.c.content).join_from(
        history, archive).where(history.c.id == rid)
    if user.role != "admin":
        query = query.where(history.c.username == user.username)
    with auth.engine().connect() as db:
        row = db.execute(query).first()
    if not row:
        raise HTTPException(404, "ไม่พบไฟล์ต้นฉบับ")
    kind, version, content = row
    if preview and kind == "brief":
        from .area_pdf import preview_bundle
        return preview_bundle(content)
    ext = "pdf" if kind in ("area","brief","owner") else "zip" if kind == "pair" else "docx"
    mime = {"pdf":"application/pdf", "zip":"application/zip",
            "docx":"application/vnd.openxmlformats-officedocument.wordprocessingml.document"}[ext]
    disposition = "inline" if preview and ext == "pdf" else "attachment"
    return Response(content, media_type=mime, headers={"Cache-Control":"private, no-store",
        "Content-Disposition":f'{disposition}; filename="TH-EVI-{kind}-{rid}-v{version}.{ext}"'})


@auth.router.get("/history")
def recent(before: int = Query(0, ge=0), user=Depends(auth.reports)):
    query = select(history, archive.c.version, archive.c.snapshot).outerjoin(archive)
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


# Keep a single recent server snapshot for the map -> preview -> export flow.
# Never extend the database expiry or retain another year's layer.
_recent_map = None


def recent_map(year):
    recent = _recent_map
    if recent and recent[0] == year and recent[1] > time.time():
        return recent[2]
    return shared_map(year)


def shared_map(year, payload=None):
    global _recent_map
    if year is None:
        _recent_map = None
    try:
        if auth.engine().dialect.name != "postgresql":
            return
        with auth.engine().begin() as db:
            if year is None:
                db.execute(delete(snapshot))
            elif payload is None:
                row = db.execute(select(snapshot.c.created, snapshot.c.payload).where(
                    snapshot.c.year == year, snapshot.c.created > int(time.time())-21600)).first()
                if row:
                    _recent_map = (year, min(time.time()+120, row.created+21600), row.payload)
                    return row.payload
            else:
                values = dict(created=int(time.time()), payload=payload)
                db.execute(pg_insert(snapshot).values(year=year, **values)
                    .on_conflict_do_update(index_elements=["year"], set_=values))
        if year is not None and payload:
            _recent_map = (year, time.time()+120, payload)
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
