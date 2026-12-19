"""Export reference points in a user-selected rectangle."""
import csv
import io
import math
from datetime import datetime, timezone
from urllib.parse import urlencode

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response

from . import spatial
from .competition import competitor_evidence

router = APIRouter()
COLUMNS = ['ประเภทข้อมูล','ชื่อสถานที่','หมวดหมู่','ละติจูด','ลองจิจูด','ที่อยู่','ตำบล','อำเภอ','จังหวัด',
           'ผู้ให้บริการ','เครือข่าย','ชนิดหัวชาร์จ','จำนวนหัวทั้งหมด','หัว CCS2','กำลังสูงสุด kW',
           'กำลังรวมสถานี kW','เวลาเปิดบริการ','สถานะการเข้าใช้','สถานะตรวจสอบ','ความเชื่อมั่น',
           'วันที่ตรวจสอบ','แหล่งข้อมูล','ลิงก์ Google Maps','รหัสข้อมูล','เวลาส่งออก UTC']


def safe(value):
    if value is None:
        return ''
    s = str(value).replace('\x00','')
    if s.lstrip(' \t\r\n').startswith(('=','+','-','@')):
        return "'"+s
    return s


@router.get('/api/reference-export.csv')
def export_reference(province: str = Query(..., min_length=1, max_length=120),
                     south: float = Query(..., ge=5, le=21), north: float = Query(..., ge=5, le=21),
                     west: float = Query(..., ge=97, le=106), east: float = Query(..., ge=97, le=106)):
    if not all(math.isfinite(x) for x in (south,north,west,east)) or south >= north or west >= east:
        raise HTTPException(422, 'กรุณาเลือกกรอบพื้นที่ที่ถูกต้อง')
    if not spatial._slug_for_province(province):
        raise HTTPException(422, 'ไม่พบจังหวัดที่เลือก')
    stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')
    out=io.StringIO(newline='')
    writer=csv.writer(out,lineterminator='\r\n')
    writer.writerow(COLUMNS)
    for kind, rows in [('POI', spatial.load_pois_for_province(province)),
                       ('สถานีชาร์จ', spatial.load_competitors_for_province(province))]:
        for row in rows:
            try: lat,lon=float(row['lat']),float(row['lon'])
            except (KeyError, TypeError, ValueError): continue
            if not (math.isfinite(lat) and math.isfinite(lon) and south <= lat <= north and west <= lon <= east):
                continue
            evidence = competitor_evidence(row) if kind == 'สถานีชาร์จ' else {}
            maps='https://www.google.com/maps/search/?'+urlencode({'api':1,'query':f'{lat:.6f},{lon:.6f}'})
            fields=[kind, row.get('name'), row.get('category'), f'{lat:.6f}', f'{lon:.6f}',
                    row.get('address') or row.get('formatted_address'), row.get('subdistrict') or row.get('tambon'),
                    row.get('district'), province, row.get('operator'), row.get('network'),
                    row.get('connector_summary') or evidence.get('charging_type'), evidence.get('guns'),
                    row.get('ccs2'), evidence.get('max_kw'), evidence.get('total_site_kw'),
                    row.get('opening_hours') or row.get('open_hours'), row.get('access_scope'),
                    row.get('verification_status'), row.get('confidence'), row.get('reviewed_on'),
                    row.get('source_url'), maps, row.get('poi_id') or row.get('station_id'), stamp]
            writer.writerow([safe(x) for x in fields])
    return Response(('\ufeff'+out.getvalue()).encode('utf-8'),media_type='text/csv; charset=utf-8',
                    headers={'Content-Disposition':'attachment; filename="TH-EVI-area-reference.csv"',
                             'Cache-Control':'no-store'})
