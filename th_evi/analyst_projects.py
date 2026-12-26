"""Projects use the same validated inputs as both report templates."""
import time
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field, ConfigDict
from sqlalchemy import Column, Integer, String, Table, JSON, Index, select, update

from . import analyst_auth as auth
from .area_pdf import Pin
from .spatial import THAILAND_PROVINCE_PAIRS

router = APIRouter(prefix="/api/analyst/projects")
projects = Table("analyst_projects", auth.schema,
    Column("id", Integer, primary_key=True),
    Column("owner", String(48), nullable=False),
    Column("revision", Integer, nullable=False),
    Column("updated", Integer, nullable=False),
    Column("details", JSON, nullable=False),
    Index("ix_projects_owner", "owner", "updated"))
changes = Table("analyst_project_changes", auth.schema,
    Column("project", Integer, primary_key=True),
    Column("revision", Integer, primary_key=True),
    Column("actor", String(48), nullable=False),
    Column("at", Integer, nullable=False),
    Column("stage", String(16), nullable=False))


class Project(Pin):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    site: str = Field(min_length=1, max_length=64)
    stage: Literal["survey", "analysis", "proposal", "presented"]
    notes: str = Field(default="", max_length=1000)
    grid: Literal[1, 0.5, 0.25]
    metric: Literal["net", "demand"]
    scenario: Literal["base"] = "base"
    mode: Literal["urban"] = "urban"
    heatmap: None = None
    competition_map: None = None
    revision: int = Field(0, ge=0)


def scope(user):
    query = select(projects)
    if user.role != "admin":
        query = query.where(projects.c.owner == user.username)
    return query


def find(db, user, pid):
    row = db.execute(scope(user).where(projects.c.id == pid)).mappings().first()
    if not row:
        raise HTTPException(404, "ไม่พบโครงการ")
    return row


@router.get("")
def listing(user=Depends(auth.reports)):
    with auth.engine().connect() as db:
        return db.execute(scope(user).order_by(projects.c.updated.desc(), projects.c.id.desc())).mappings().all()


@router.get("/{pid}/timeline")
def timeline(pid: int, user=Depends(auth.reports)):
    with auth.engine().connect() as db:
        find(db, user, pid)
        return db.execute(select(changes).where(changes.c.project == pid)
            .order_by(changes.c.revision.desc())).mappings().all()


@router.post("", dependencies=[Depends(auth.same_site)])
def create(body: Project, user=Depends(auth.reports)):
    return save(None, body, user)


@router.put("/{pid}", dependencies=[Depends(auth.same_site)])
def edit(pid: int, body: Project, user=Depends(auth.reports)):
    return save(pid, body, user)


def save(pid, body, user):
    if body.province not in dict(THAILAND_PROVINCE_PAIRS).values():
        raise HTTPException(422, "จังหวัดไม่ถูกต้อง")
    details = body.model_dump(mode="json", exclude={"revision","heatmap","competition_map","archive_project"})
    details["rate"] = details.pop("share")
    now = int(time.time())
    with auth.engine().begin() as db:
        if pid is None:
            revision = 1
            pid = db.execute(projects.insert().values(owner=user.username, revision=revision,
                updated=now, details=details)).inserted_primary_key[0]
            changed = True
        else:
            old = find(db, user, pid)
            changed = old.details["stage"] != body.stage
            revision = body.revision + 1
            result = db.execute(update(projects).where(projects.c.id == pid,
                projects.c.revision == body.revision).values(updated=now, revision=revision, details=details))
            if not result.rowcount:
                raise HTTPException(409, "มีการแก้ไขแล้ว โปรดเปิดโครงการล่าสุดก่อนบันทึก")
        if changed:
            db.execute(changes.insert().values(project=pid, revision=revision, at=now,
                actor=user.username, stage=body.stage))
        return dict(find(db, user, pid))


@router.post("/preview", dependencies=[Depends(auth.same_site)])
def preview(pin: Pin, user=Depends(auth.reports)):
    from .area_pdf import Report
    if pin.province not in dict(THAILAND_PROVINCE_PAIRS).values() or pin.heatmap or pin.competition_map:
        raise HTTPException(422)
    report = Report(pin)
    plan = report.proposal
    extra = {}
    if pin.brief_pdf:
        from .analyst_forecast import screen
        values, basis, confidence = screen(report)
        system = report.system_proposal
        extra["brief"] = dict(
            targets=[float(x) for x in values], basis=basis, confidence=confidence,
            defaults=[float(v) for _, v, _ in system.cases] if system.demand is not None else [],
            conclusion=plan.conclusion, reason=plan.reason,
            served=float(plan.rows[1][1]["sessions"]) if values else None,
        )
    if pin.invest_capex:
        from .analyst_investment import summary
        extra["investment"] = summary(pin, plan)
    return {"nearby": [f"{r['name']} · {km:.2f} กม." for km,r in report.pois[:3]],
            "stations": [f"{name} · {km:.2f} กม." for km,_,name,*_ in report.nearby_dc[:3]],
            "station": plan.description, "basis": plan.basis.splitlines()[0],
            **extra,
            "targets": [float(target) for _, target, _ in plan.cases] if plan.demand is not None else [],
            "rivals": sum(distance <= 3 for distance, _ in report.rivals)}
