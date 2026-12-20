"""Private team pipeline. Public map and survey APIs never expose sales notes."""
import hashlib
import hmac
from datetime import date, datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import JSON, Column, Integer, String, UniqueConstraint, select, text
from sqlalchemy.exc import IntegrityError

from . import db


class SalesSnapshot(db.Base):
    __tablename__ = "sales_map_inventory"
    province = Column(String, primary_key=True)
    records = Column(JSON, nullable=False)
    stations = Column(JSON, nullable=False)


class SalesAccess(db.Base):
    __tablename__ = "sales_access"
    role = Column(String, primary_key=True)
    digest = Column(String, nullable=False)


class Lead(db.Base):
    __tablename__ = "sales_leads"
    id = Column(Integer, primary_key=True)
    province = Column(String, nullable=False, index=True)
    identity = Column(String, nullable=False)
    position = Column(String, nullable=False)
    details = Column(JSON, nullable=False)
    version = Column(Integer, nullable=False, default=1)
    __mapper_args__ = {"version_id_col": version}
    __table_args__ = (UniqueConstraint("province","identity"), UniqueConstraint("province","position"))


class Details(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid", allow_inf_nan=False)
    province: str = Field(min_length=1,max_length=80)
    name: str = Field(min_length=1,max_length=180)
    lat: float = Field(ge=5,le=21)
    lon: float = Field(ge=97,le=106)
    poi_id: str = Field("",max_length=200)
    category: str = Field("",max_length=120)
    district: str = Field("",max_length=120)
    phone: str = Field("",max_length=100)
    contact: str = Field("",max_length=140)
    owner: str = Field(min_length=1,max_length=120)
    stage: Literal["ใหม่","รอติดต่อ","ติดต่อแล้ว","สนใจ","นัดสำรวจ","เสนอราคาแล้ว","ปิดการขาย","พักติดตาม","ไม่สนใจ"]
    interest: Literal["ยังไม่ระบุ","AC","DC","AC/DC"] = "ยังไม่ระบุ"
    follow: date | None = None
    note: str = Field("",max_length=2000)
    metric: str = Field("",max_length=140)
    address: str = Field("",max_length=400)
    source_url: str = Field("",max_length=800)
    version: int = 0


def session(response: Response, authorization: str = Header("")):
    response.headers["Cache-Control"] = "no-store"
    if not authorization.startswith("Bearer ") or len(authorization) < 30:
        raise HTTPException(401, "กรุณาใส่รหัสทีม")
    with db.get_session_factory()() as s:
        access = s.get(SalesAccess, "team")
        if not access or not hmac.compare_digest(access.digest, hashlib.sha256(authorization[7:].encode()).hexdigest()):
            raise HTTPException(401, "รหัสทีมไม่ถูกต้อง")
        yield s


router = APIRouter(prefix="/api/sales")


def view(row):
    return dict(row.details, id=row.id, version=row.version)


@router.get("")
def list_sales(province: str, s=Depends(session)):
    return [view(r) for r in s.scalars(select(Lead).where(Lead.province == province).order_by(Lead.id.desc()))]


def payload(d, previous=None):
    action = dict(stage=d.stage, owner=d.owner, note=d.note, follow=d.follow.isoformat() if d.follow else None,
                  at=datetime.now(timezone.utc).isoformat())
    return dict(d.model_dump(mode="json",exclude={"version"}), history=(previous or [])+[action])


@router.post("")
def create(d: Details, s=Depends(session)):
    pos = f"{d.lat:.6f},{d.lon:.6f}"
    key = d.poi_id or pos
    if s.bind.dialect.name == "postgresql":
        s.execute(text("SELECT pg_advisory_xact_lock(hashtext(:p))"), {"p":"sales:"+d.province})
    for row in s.scalars(select(Lead).where(Lead.province==d.province)):
        v = row.details
        distance = ((v["lat"]-d.lat)*111000)**2 + ((v["lon"]-d.lon)*105000)**2
        if row.identity == key or distance < 4 or (distance < 2500 and v["name"].casefold()==d.name.casefold()):
            raise HTTPException(409, "มี Lead แล้ว ผู้รับผิดชอบ "+v["owner"])
    row = Lead(province=d.province, identity=key, position=pos, details=payload(d))
    s.add(row)
    try:
        s.commit()
    except IntegrityError:
        raise HTTPException(409, "มี Lead แล้ว กรุณาโหลดใหม่")
    return view(row)


@router.patch("/{lead_id}")
def edit(lead_id: int, d: Details, s=Depends(session)):
    from sqlalchemy.orm.exc import StaleDataError
    row = s.get(Lead, lead_id)
    if not row:
        raise HTTPException(404, "ไม่พบ Lead")
    if row.version != d.version:
        raise HTTPException(409, "มีคนแก้ไขแล้ว ปิดหน้าต่างแล้วโหลดใหม่")
    if any(row.details[k]!=getattr(d,k) for k in ("province","lat","lon","poi_id")):
        raise HTTPException(422, "ไม่สามารถเปลี่ยนพิกัดของ Lead")
    row.details = payload(d, row.details["history"])
    try:
        s.commit()
    except StaleDataError:
        raise HTTPException(409, "มีคนแก้ไขแล้ว กรุณาโหลดใหม่")
    return view(row)
