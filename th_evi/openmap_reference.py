"""Named OpenStreetMap points from the current OpenFreeMap vector tiles.

The tile layer is a display-oriented subset, not a complete OSM extract.
"""
import concurrent.futures
from functools import lru_cache
import json
import math
from urllib.request import Request, urlopen
from urllib.parse import urlparse

import mapbox_vector_tile

ZOOM = 14
SIDE = 1 << ZOOM
MAX_TILES = 16
CLASSES = {'university','hotel','resort','hostel','guest_house','convenience','department_store','shop','grocery','hospital','college','school','fuel','lodging','restaurant','cafe',
           'fast_food','attraction','museum','park','bus','railway','ferry','stadium','entertainment',
           'charging_station','car_charging','supermarket','marketplace','mall','pharmacy'}


def _tile(lat,lon):
    return (int((lon+180)/360*SIDE),int((1-math.asinh(math.tan(math.radians(lat)))/math.pi)*SIDE/2))


def _get(url, limit):
    req=Request(url,headers={'User-Agent':'TH-EVI reference export/1.0','Accept':'application/json, application/x-protobuf, */*'})
    with urlopen(req,timeout=8) as response:
        result=response.read(limit+1)
        if len(result)>limit: raise ValueError('map response exceeds limit')
        return result


@lru_cache(maxsize=256)
def _read_tile(template,x,y):
    url=template.replace('{z}',str(ZOOM)).replace('{x}',str(x)).replace('{y}',str(y))
    return mapbox_vector_tile.decode(_get(url,4_000_000),default_options={'y_coord_down':True}).get('poi',{}).get('features',[])


def search(south,north,west,east):
    x1,y1=_tile(north,west);x2,y2=_tile(south,east)
    if (x2-x1+1)*(y2-y1+1)>MAX_TILES:
        return [], 'too_large'
    try:
        meta=json.loads(_get('https://tiles.openfreemap.org/planet',1_000_000))
        template=meta['tiles'][0]
        u=urlparse(template)
        if u.scheme!='https' or u.netloc!='tiles.openfreemap.org' or not u.path.startswith('/planet/'):
            raise ValueError('unexpected map tile host')
        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
            futures={(x,y):pool.submit(_read_tile,template,x,y) for x in range(x1,x2+1) for y in range(y1,y2+1)}
            tiledata=[(xy,f.result()) for xy,f in futures.items()]
        rows=[];seen=set()
        for (x,y),features in tiledata:
            for feature in features:
                props=feature.get('properties',{}); geom=feature.get('geometry',{})
                name=props.get('name:th') or props.get('name') or props.get('name:en')
                kind=props.get('subclass') or props.get('class')
                if not name or not ({props.get('class'),kind} & CLASSES) or geom.get('type')!='Point':continue
                a,b=geom['coordinates'][:2]
                lon=(x+a/4096)/SIDE*360-180
                lat=math.degrees(math.atan(math.sinh(math.pi*(1-2*(y+b/4096)/SIDE))))
                if not south<=lat<=north or not west<=lon<=east:continue
                marker=(name,round(lat,5),round(lon,5))
                if marker in seen:continue
                seen.add(marker)
                is_charger=kind in {'charging_station','car_charging'} or props.get('class') in {'charging_station','car_charging'}
                rows.append({'name':name,'category':kind,'lat':lat,'lon':lon,'is_charger':is_charger,'_public':True,
                             'source_url':'https://www.openstreetmap.org/copyright',
                             'verification_status':'OSM map context - unverified',
                             'poi_id':f"OSM-vector-{feature.get('id','')}"})
        return rows, 'ok'
    except Exception:
        # Do not silently advertise complete public-map coverage on failure.
        return [], 'unavailable'
