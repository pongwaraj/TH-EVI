"""Shared Places UI Kit admission control. No search strings or coordinates stored."""
import logging
import os
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import Column, Integer, String, Table
from sqlalchemy.exc import SQLAlchemyError

from . import analyst_auth as auth

router = APIRouter(prefix="/api/analyst/places")
usage = Table("analyst_places_usage", auth.schema,
    Column("period", String(10), primary_key=True),
    Column("reserved", Integer, nullable=False))


def settings():
    # Dedicated restricted browser key only. Operator must first verify that
    # billing-account-wide free allowance and provider quotas are available.
    if os.getenv("TH_EVI_PLACES_QUOTA_VERIFIED") != "yes":
        return None
    key = os.getenv("TH_EVI_PLACES_BROWSER_KEY", "").strip()
    try:
        cap = min(int(os.getenv("TH_EVI_PLACES_MONTHLY_LIMIT", "7750")), 7750)
    except ValueError:
        return None
    if not key or cap <= 0:
        return None
    return key, cap


class Exhausted(Exception):
    pass


def reserve(cap, now):
    from sqlalchemy.dialects.postgresql import insert as pg
    from sqlalchemy.dialects.sqlite import insert as sqlite
    # At most 32 UTC day buckets can overlap a Google billing month.
    with auth.engine().begin() as db:
        insert = pg if db.dialect.name == "postgresql" else sqlite
        for period, limit in ((now.strftime("%Y-%m"), cap), (now.strftime("%Y-%m-%d"), 250)):
            count = db.scalar(insert(usage).values(period=period, reserved=1)
                .on_conflict_do_update(index_elements=[usage.c.period],
                    set_={"reserved":usage.c.reserved+1}, where=usage.c.reserved < limit)
                .returning(usage.c.reserved))
            if count is None:
                raise Exhausted()


@router.get("/status")
def status(request: Request, response: Response):
    response.headers["Cache-Control"] = "private, no-store"
    return {"enabled": bool(settings() and auth.current(request))}


@router.post("/reserve", dependencies=[Depends(auth.same_site)])
def admit(user=Depends(auth.staff)):
    config = settings()
    if not config:
        return {"enabled":False}
    key, cap = config
    try:
        reserve(cap, datetime.now(timezone.utc))
    except Exhausted:
        return {"enabled":False, "reason":"limit"}
    except SQLAlchemyError:
        logging.getLogger(__name__).warning("Places quota check unavailable")
        return {"enabled":False, "reason":"unavailable"}
    return {"enabled":True, "key":key}
