"""Phayao overnight screening. This layer never adds sessions to road demand."""
from collections import defaultdict
from functools import lru_cache
import math

from shapely.affinity import scale
from shapely.geometry import Point

from .phayao_water import lake, land_cell, on_water
from .poi_groups import business_group

# Reviewed OSM duplicates. Suppress the alternate node during live tile refresh.
ALIASES = {"130383126391": "5578553302", "54050118301": "54049911321"}
LEAD_FIELDS = {
    "rooms": "จำนวนห้องตามแหล่งข้อมูล", "parking": "ที่จอดรถ", "ev_report": "ข้อมูลจุดชาร์จเดิม",
    "shore_m": "ระยะตรงถึงขอบกว๊าน (เมตร)", "next_step": "แนวทางติดตาม", "charger_fit": "แนวทาง AC/DC",
    "contact_source": "ที่มาข้อมูลติดต่อ", "facility_source": "ที่มาข้อมูลห้องพักและที่จอด",
}


@lru_cache(maxsize=1)
def shoreline():
    return scale(lake(), xfact=105200, yfact=110700, origin=(0, 0)).exterior


def enrich(row):
    if business_group(row) != "hotel":
        return row
    result = dict(row)
    result["shore_m"] = round(shoreline().distance(Point(float(row["lon"])*105200, float(row["lat"])*110700)))
    parking = row.get("parking") or ""
    if row.get("ev_report"):
        action = "ตรวจหัวชาร์จเดิมและการใช้งานก่อนเสนอเพิ่ม"
    elif "นอกพื้นที่" in parking:
        action = "ตรวจเจ้าของลานและสิทธิ์ติดตั้ง"
    elif "ในพื้นที่" in parking:
        action = "นัดสำรวจช่องจอดค้างคืนและกำลังไฟ"
    else:
        action = "ยืนยันลานจอดและสิทธิ์ใช้ข้ามคืน"
    result.update(next_step=action, charger_fit="ประเมิน AC ค้างคืน · DC ต้องสำรวจรถแวะระยะสั้น")
    return result


def hotels(rows):
    return [r for r in rows if business_group(r) == "hotel" and not on_water(r)]


def destination_surface(rows, resolution_km, hours):
    # One property belongs to one cell. Unknown room counts receive only the
    # property component. Cap each room count at 100 before applying the parking window.
    dy, dx = resolution_km/111, resolution_km/(111*math.cos(math.radians(19.17)))
    cells = defaultdict(list)
    for row in hotels(rows):
        key = (math.floor((float(row["lat"])-19)/dy), math.floor((float(row["lon"])-100)/dx))
        cells[key].append(row)
    points = []
    for (i, j), sites in sorted(cells.items()):
        y, x = 19+(i+.5)*dy, 100+(j+.5)*dx
        land = land_cell(y, x, dy/2, dx/2)
        if land is None:
            continue
        lat, lon, polygons = land
        rooms = [int(r["rooms"]) for r in sites if str(r.get("rooms") or "").isdigit()]
        score = len(sites) + sum(min(n, 100) for n in rooms)*hours/800
        points.append(dict(lat=lat, lon=lon, bounds=[[y-dy/2,x-dx/2],[y+dy/2,x+dx/2]],
                           land_polygons=polygons, hotels=len(sites), known_rooms=sum(rooms),
                           sites_with_rooms=len(rooms), room_hours=sum(rooms)*hours,
                           score=round(score, 2), ids=[r["poi_id"] for r in sites]))
    peak = max((p["score"] for p in points), default=1)
    for point in points:
        point["intensity"] = round(point["score"]/peak, 4)
    return dict(province="Phayao", resolution_km=resolution_km, points=points,
                assumed_hours=hours, metric="lodging_screening_index", forecast_available=False)
