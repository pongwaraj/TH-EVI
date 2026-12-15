"""Transparent DC screening pressure, not observed competitor sales or capacity."""

from __future__ import annotations

from math import asin, cos, exp, isfinite, radians, sin, sqrt
import re

METHOD = "dc_shared_power_pressure_v2_not_sales"


def positive_number(value):
    if isinstance(value, bool):
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if isfinite(result) and result > 0 else None


def distance_km(lat, lon, other_lat, other_lon):
    a, b = radians(lat), radians(other_lat)
    h = sin((b - a) / 2) ** 2 + cos(a) * cos(b) * sin(radians(other_lon - lon) / 2) ** 2
    return 6371.0088 * 2 * asin(sqrt(min(1, h)))


def competitor_evidence(row: dict) -> dict:
    power_text = str(row.get("power_summary") or "")
    text = " ".join(str(row.get(k) or "") for k in
                    ("connector_summary", "power_summary", "charger_type", "charging_type"))
    assumed = bool(re.search(r"model[l]?ed|modeling assumption|interim|assumed|conservatively as", power_text, re.I))
    kw = next((v for k in ("max_kw", "power_kw", "kw")
               if (v := positive_number(row.get(k))) is not None), None)
    site_kw = positive_number(row.get("total_site_kw"))
    # Old inventories sometimes placed a site rating in the maximum field.
    if kw and any(float(v) == kw for v in re.findall(
            r"(\d+(?:\.\d+)?)\s*kW\s*(?:total|site power)", power_text, re.I)):
        kw = None
    # Never interpret a bare number, year, or site-total rating as per-gun power.
    if kw is None and not re.search(r"\btotal\b|site power", power_text, re.I):
        values = re.findall(r"(\d+(?:\.\d+)?)\s*kW\b", power_text, re.I)
        kw = max((float(v) for v in values), default=None)
    if assumed:
        kw = None
    guns = next((v for k in ("guns", "gun_count", "connector_count")
                 if (v := positive_number(row.get(k))) is not None), None)
    if guns is None:
        match = re.search(r"(\d+)\s*(?:guns|heads|CCS2|DC connectors)", text, re.I)
        guns = float(match.group(1)) if match else None
    if assumed:
        guns = None
        site_kw = None
    if guns is not None and guns != int(guns):
        guns = None
    has_dc = bool(re.search(r"\bDC\b|CCS|CHAdeMO|supercharg", text, re.I))
    has_ac = bool(re.search(r"\bAC\b|type\s*2", text, re.I))
    dc_flag = str(row.get("dc_fast", "")).strip().lower()
    if dc_flag in {"false", "no", "0"}:
        kind = "ac" if has_ac else "non_dc"
    else:
        kind = "dc" if has_dc or dc_flag in {"true", "yes", "1"} else "ac" if has_ac else "unknown"
    public = str(row.get("public_access", "")).lower() not in {"false", "no", "private", "0"}
    status = str(row.get("verification_status") or "").lower()
    inactive = {"closed", "removed", "offline", "inactive"}
    active = status not in inactive and str(row.get("status", "")).strip().lower() not in inactive
    active = active and str(row.get("active", "")).lower() not in {"false", "no", "0"}
    # With a shared power pool, simultaneous equal sharing is a screening
    # assumption only. Never publish this proxy as the rating of a connector.
    shared = site_kw / guns if site_kw and guns else None
    effective = min(kw, shared) if kw and shared else kw or shared
    restricted = row.get("access_scope") in {"brand_access_unconfirmed", "pending_review"}
    ccs2 = positive_number(row.get("ccs2"))
    compatible = min(ccs2, guns) if ccs2 and guns else guns
    return {
        "station_id": row.get("station_id") or row.get("name"),
        "name": row.get("name") or row.get("station_id") or "Competitor",
        "network": row.get("network") or row.get("operator") or "unknown",
        "charging_type": kind, "max_kw": kw, "guns": guns,
        "total_site_kw": site_kw, "pressure_kw_per_head": effective,
        "compatible_guns": compatible, "review_note": row.get("review_note"),
        "price_per_kwh": positive_number(row.get("price_per_kwh")),
        "reviewed_on": row.get("reviewed_on"), "opening_hours": row.get("opening_hours"),
        "power_evidence": "assumed_not_verified" if assumed else "specified" if kw else "site_total_only" if site_kw else "unknown",
        "access_scope": row.get("access_scope") or None,
        "source_url": row.get("source_url"), "verification_status": status or "unknown",
        "direct_dc_eligible": public and active and not restricted and kind == "dc" and effective is not None,
        "public_active": public and active,
    }


def dc_support_anchors(rows: list[dict]) -> list[dict]:
    """Keep legacy default power and gun counts out of the pilot coverage mask."""
    anchors = []
    for row in rows:
        item = competitor_evidence(row)
        if item["direct_dc_eligible"] and item["guns"]:
            anchors.append({**row, "guns": int(item["compatible_guns"]), "max_kw": item["pressure_kw_per_head"],
                            "power_summary": ""})
    return anchors


def dc_competition_pressure(lat: float, lon: float, rows: list[dict], radius_km: float = 3.0) -> dict:
    """Uncalibrated relative pressure; 25 kW has no artificial power floor.

    Unknowns are reported, not silently filled. The optional upper bound is a
    missing-data envelope, not a statistical prediction interval. Road detours,
    prices, queues and uptime remain unmodelled.
    """
    pressure = 0.0
    contributions, uncertain = [], []
    skipped = 0
    for row in rows:
        try:
            a, b = float(row["lat"]), float(row["lon"])
            if not (isfinite(a) and isfinite(b) and -90 <= a <= 90 and -180 <= b <= 180):
                raise ValueError
        except (KeyError, TypeError, ValueError):
            skipped += 1
            continue
        distance = distance_km(lat, lon, a, b)
        if distance > radius_km * 3:
            continue
        item = competitor_evidence(row)
        item["distance_km"] = distance
        item["pressure"] = 0.0
        if item["direct_dc_eligible"]:
            count_factor = sqrt(item["compatible_guns"]) if item["compatible_guns"] else 1.0
            item["pressure"] = item["pressure_kw_per_head"] / 120.0 * count_factor * exp(-(distance / radius_km) ** 2)
            pressure += item["pressure"]
        if item["public_active"] and item["charging_type"] in {"dc", "unknown"} and (
            not item["direct_dc_eligible"] or item["guns"] is None
        ):
            uncertain.append(item["station_id"])
        contributions.append(item)
    share = pressure / (1.0 + pressure)
    contributions.sort(key=lambda item: item["pressure"], reverse=True)
    return {
        "method": METHOD,
        "pressure": pressure, "competition_share": share,
        "competition_share_missing_data_bounds": [share, 1.0 if uncertain else share],
        "unknown_station_ids": uncertain, "skipped_without_coordinates": skipped,
        "contributions": contributions,
    }
