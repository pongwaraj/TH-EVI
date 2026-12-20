"""Export reference points in a user-selected rectangle."""
import csv
import io
import math
import os
from datetime import datetime, timezone
from urllib.parse import urlencode

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response

from . import spatial
from .phayao_water import on_water
from .phayao_sales import prioritize
from .phayao_destination import ALIASES, LEAD_FIELDS, destination_surface, enrich, hotels
from .poi_groups import LABELS, business_group
from .db import get_session_factory, POIReference, ChargerCompetitor
from sqlalchemy import select
from .competition import competitor_evidence
from .openmap_reference import search as search_openmap

router = APIRouter()
COLUMNS = ['ประเภทข้อมูล','ชื่อสถานที่','หมวดหมู่','ละติจูด','ลองจิจูด','ที่อยู่','ตำบล','อำเภอ','จังหวัด',
           'ผู้ให้บริการ','เครือข่าย','ชนิดหัวชาร์จ','จำนวนหัวทั้งหมด','หัว CCS2','กำลังสูงสุด kW',
           'กำลังรวมสถานี kW','เวลาเปิดบริการ','สถานะการเข้าใช้','สถานะตรวจสอบ','ความเชื่อมั่น',
           'วันที่ตรวจสอบ','แหล่งข้อมูล','ลิงก์ Google Maps','รหัสข้อมูล','เวลาส่งออก UTC','กลุ่มธุรกิจ','โทรศัพท์','เว็บไซต์', *LEAD_FIELDS.values()]


def safe(value):
    if value is None:
        return ''
    s = str(value).replace('\x00','')
    if s.lstrip(' \t\r\n').startswith(('=','+','-','@')):
        return "'"+s
    return s


def map_pois(province, *, fresh=False):
    """Keep business prospects separate from weighted demand anchors."""
    loader = spatial.load_pois_for_province
    if fresh:
        loader = getattr(loader, "__wrapped__", loader)
    rows = loader(province)
    if spatial._slug_for_province(province) != "phayao":
        return rows

    inventory = {r["poi_id"]: r for r in spatial._read_csv(
        spatial.DATA_DIR / "poi_phayao_business.csv")}
    result = []
    for row in rows:
        if str(row.get("osm_vector_id")) in ALIASES or row.get("poi_id") in {
            "phayao_osm_node_13038312639", "phayao_osm_node_5405011830"}:
            continue
        extra = inventory.pop(row.get("poi_id"), {})
        # Retain reviewed coordinates and DB fields over map-derived metadata.
        merged = {**extra, **{k: v for k, v in row.items() if v not in (None, "")}}
        if row.get("poi_id") == "tops_plaza_phayao":
            merged["category"] = "shopping_mall"
        result.append(merged)
    result.extend(r for key, r in inventory.items() if key.startswith(("phayao_osm_", "phayao_stay_")))
    reviews = {r["poi_id"]: r for r in spatial._read_csv(spatial.DATA_DIR / "phayao_hotel_review.csv")}
    stations = spatial.load_competitors_for_province(province, include_nationwide_kml=False)
    return prioritize([enrich(r) for r in result], reviews, stations)


@router.get("/api/heatmap/phayao-destination")
def overnight(resolution_km: float = 0.5, hours: int = Query(8, ge=1, le=24)):
    if resolution_km not in (0.25, 0.5, 1.0):
        raise HTTPException(422, "เลือกความละเอียด 250, 500 หรือ 1000 เมตร")
    return destination_surface(map_pois("Phayao"), resolution_km, hours)


@router.get("/api/phayao/hotel-leads.csv")
def hotel_leads(sort: str = Query("ac", pattern="^(ac|dc)$")):
    out = io.StringIO(newline="")
    writer = csv.writer(out)
    first = [f"{sort}_rank", f"{sort}_tier"]
    columns = {
        **{k: LEAD_FIELDS[k] for k in first},
        "name": "ชื่อที่พัก", "district": "อำเภอ", "phone": "โทรศัพท์",
        "next_step": "แนวทางติดตาม", f"{sort}_reason": LEAD_FIELDS[f"{sort}_reason"],
        "rooms": LEAD_FIELDS["rooms"], "parking": LEAD_FIELDS["parking"],
        "parking_spaces": LEAD_FIELDS["parking_spaces"], "ev_status": LEAD_FIELDS["ev_status"],
        "ev_report": LEAD_FIELDS["ev_report"], "sales_note": LEAD_FIELDS["sales_note"],
        "address": "ที่อยู่", "lat": "ละติจูด", "lon": "ลองจิจูด", "maps": "Google Maps",
        "website": "เว็บไซต์", **LEAD_FIELDS, "source_url": "แหล่งพิกัด", "poi_id": "รหัส POI",
        "verification_status": "สถานะข้อมูล", "reviewed_on": "วันที่ทบทวนข้อมูล",
    }
    follow_up = ["ผู้รับผิดชอบ", "ผลสำรวจ", "วันที่ติดตาม", "จำนวนช่องที่ใช้ได้", "ชั่วโมงจอดจริง",
                 "ห้องเปิดขายจริง", "หัว AC ที่ใช้งานได้", "หัว DC ที่ใช้งานได้", "กำลังไฟที่เหลือ", "การรับรถภายนอก"]
    writer.writerow([*columns.values(), *follow_up])
    leads = hotels(map_pois("Phayao", fresh=True))
    for row in sorted(leads, key=lambda r: r.get(sort+"_rank", math.inf)):
        row["maps"] = "https://www.google.com/maps/search/?" + urlencode({"api":1, "query":f"{row['lat']},{row['lon']}"})
        writer.writerow([safe(row.get(k)) for k in columns] + [""] * len(follow_up))
    return Response(out.getvalue().encode("utf-8-sig"), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="TH-EVI-Phayao-Hotel-Leads-{sort}.csv"',
                             "Cache-Control": "no-store"})


def split_public(public_rows, poi_rows, station_rows):
    # Keep distinct names or entrances. Suppress matching named records within
    # 35 metres so that the same mapped place is not routinely exported twice.
    known = [(str(r.get('name') or '').casefold().strip(), r) for r in [*poi_rows, *station_rows]]
    mapped = {"OSM-vector-" + r["osm_vector_id"] for r in poi_rows if r.get("osm_vector_id")}
    mapped.update({"OSM-vector-" + key for key, target in ALIASES.items() if "OSM-vector-" + target in mapped})
    public_pois, public_stations = [], []
    for row in public_rows:
        if row.get("poi_id") in mapped or (mapped and on_water(row)):
            continue
        duplicate = False
        for name, other in known:
            try:
                if name == str(row['name']).casefold().strip() and spatial.km_between(row['lat'],row['lon'],float(other['lat']),float(other['lon'])) <= .035:
                    duplicate = True
                    break
            except (KeyError, TypeError, ValueError):
                continue
        if not duplicate:
            (public_stations if row['is_charger'] else public_pois).append({**row, '_public': True})
    return public_pois, public_stations


def reference_rows(province, sales, fresh=False):
    from .sales_catalog import overlay
    loader = spatial.load_competitors_for_province
    if fresh:
        loader = getattr(loader, "__wrapped__", loader)
    pois, stations = map_pois(province, fresh=fresh), loader(province)
    if sales:
        return overlay(pois, province, "poi"), overlay(stations, province, "station")
    return pois, stations


@router.get('/api/pois/nearby')
def nearby_pois(province: str = Query(..., min_length=1, max_length=120),
                south: float = Query(..., ge=5, le=21), north: float = Query(..., ge=5, le=21),
                west: float = Query(..., ge=97, le=106), east: float = Query(..., ge=97, le=106),
                sales: bool = False):
    if south >= north or west >= east or not spatial._slug_for_province(province):
        raise HTTPException(422, 'กรุณาเลือกจังหวัดและพื้นที่ให้ถูกต้อง')
    rows, status = search_openmap(south, north, west, east)
    if not rows:
        return {"pois": [], "status": status}
    pois, stations = reference_rows(province, sales)
    pois, _ = split_public(rows, pois, stations)
    return {"pois": [dict(row, business_group=business_group(row)) for row in pois], "status": status}


@router.get('/api/reference-export.csv')
def export_reference(province: str = Query(..., min_length=1, max_length=120),
                     south: float = Query(..., ge=5, le=21), north: float = Query(..., ge=5, le=21),
                     west: float = Query(..., ge=97, le=106), east: float = Query(..., ge=97, le=106),
                     poi_groups: str | None = None, sales: bool = False):
    selected = set(LABELS) if poi_groups is None else set(filter(None, poi_groups.split(',')))
    if selected - LABELS.keys():
        raise HTTPException(422, 'กลุ่มธุรกิจไม่ถูกต้อง')
    if not all(math.isfinite(x) for x in (south,north,west,east)) or south >= north or west >= east:
        raise HTTPException(422, 'กรุณาเลือกกรอบพื้นที่ที่ถูกต้อง')
    if not spatial._slug_for_province(province):
        raise HTTPException(422, 'ไม่พบจังหวัดที่เลือก')
    # Never present a database outage as an empty selection. The map's
    # loaders can intentionally fall back to seed files on errors.
    if any(os.environ.get(k) for k in ("TH_EVI_DB_URL", "DATABASE_URL", "POSTGRES_URL")):
        try:
            with get_session_factory()() as session:
                session.execute(select(POIReference.id).limit(1)).first()
                session.execute(select(ChargerCompetitor.id).limit(1)).first()
        except Exception as exc:
            raise HTTPException(503, 'ฐานข้อมูล POI และสถานีชาร์จขัดข้อง กรุณาลองใหม่') from exc
    stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')
    out=io.StringIO(newline='')
    writer=csv.writer(out,lineterminator='\r\n')
    writer.writerow(COLUMNS)
    # Fetch fresh rows for each export. Map caches may contain an old snapshot.
    poi_rows, station_rows = reference_rows(province, sales, fresh=True)
    public_rows, public_status = search_openmap(south, north, west, east)
    public_count = 0
    counts = {"POI": 0, "สถานีชาร์จ": 0}
    public_pois, public_stations = split_public(public_rows, poi_rows, station_rows)
    for kind, rows in [('POI', [*poi_rows, *public_pois]),
                       ('สถานีชาร์จ', [*station_rows, *public_stations])]:
        for row in rows:
            try: lat,lon=float(row['lat']),float(row['lon'])
            except (KeyError, TypeError, ValueError): continue
            if not (math.isfinite(lat) and math.isfinite(lon) and south <= lat <= north and west <= lon <= east):
                continue
            group = business_group(row) if kind == 'POI' else None
            if group and group not in selected:
                continue
            public_count += int(bool(row.get('_public')))
            evidence = competitor_evidence(row) if kind == 'สถานีชาร์จ' else {}
            maps='https://www.google.com/maps/search/?'+urlencode({'api':1,'query':f'{lat:.6f},{lon:.6f}'})
            fields=[kind, row.get('name'), row.get('category'), f'{lat:.6f}', f'{lon:.6f}',
                    row.get('address') or row.get('formatted_address'), row.get('subdistrict') or row.get('tambon'),
                    row.get('district'), row.get('province') or ('' if row.get('_public') else province), row.get('operator'), row.get('network'),
                    row.get('connector_summary') or evidence.get('charging_type'), evidence.get('guns'),
                    row.get('ccs2'), evidence.get('max_kw'), evidence.get('total_site_kw'),
                    row.get('opening_hours') or row.get('open_hours'), row.get('access_scope'),
                    row.get('verification_status'), row.get('confidence'), row.get('reviewed_on'),
                    row.get('source_url'), maps, row.get('poi_id') or row.get('station_id'), stamp,
                    LABELS[group]['th'] if group else '', row.get('phone') or row.get('contact:phone'),
                    row.get('website') or row.get('contact:website'), *[row.get(k) for k in LEAD_FIELDS]]
            writer.writerow([safe(x) for x in fields])
            counts[kind] += 1
    return Response(('\ufeff'+out.getvalue()).encode('utf-8'),media_type='text/csv; charset=utf-8',
                    headers={'Content-Disposition':'attachment; filename="TH-EVI-area-reference.csv"',
                             'Cache-Control':'no-store', 'X-POI-Count':str(counts['POI']),
                             'X-Station-Count':str(counts['สถานีชาร์จ']), 'X-OpenMap-Status':public_status,
                             'X-OpenMap-Count':str(public_count)})
