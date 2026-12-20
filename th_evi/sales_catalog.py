"""Sales-only reference overlays. Never feed these rows into spatial demand."""
import csv
import json
from functools import lru_cache
from . import spatial


@lru_cache(maxsize=1)
def catalog():
    from . import db
    from .sales import SalesSnapshot
    from sqlalchemy.exc import SQLAlchemyError
    if db.get_database_url().startswith("postgresql"):
        try:
            with db.get_session_factory()() as session:
                rows = session.query(SalesSnapshot).all()
                if len(rows) == 2:
                    return [r for a in rows for r in a.records], [s for a in rows for s in a.stations]
        except SQLAlchemyError:
            pass
    return bundled()


def bundled():
    with (spatial.DATA_DIR / "sales_north.csv").open(encoding="utf8", newline="") as f:
        records = list(csv.DictReader(f))
    stations = json.loads((spatial.DATA_DIR / "sales_pea.json").read_text(encoding="utf8"))
    return records, stations


def overlay(rows, province, kind):
    slug = spatial._slug_for_province(province)
    if slug not in ("chiang_mai", "chiang_rai"):
        return rows
    name = spatial.SLUG_TO_CANONICAL_PROVINCE[slug]
    source, updates = catalog()
    key = kind + "_id"
    points = {row.get(key) or object(): dict(row) for row in rows}
    for item in source:
        if item["province"] != name:
            continue
        ref = item["ref"]
        if item["kind"] == kind:
            points.setdefault(ref, dict(item, **{key:ref}, lat=float(item["lat"]), lon=float(item["lon"])))
        elif kind == "poi" and item["kind"] == "metadata" and ref in points:
            points[ref]["district"] = item["district"]
    if kind == "station":
        for item in updates:
            if item["province"] != name:
                continue
            ref = item[key]
            if ref in points or item["new"]:
                points[ref] = {**points.get(ref, {}), **item}
    return list(points.values())
