"""Build offline 1 km allocation from WorldPop 2025 and Thai province shapes."""
from pathlib import Path
import csv,json
import numpy as np
from PIL import Image
import shapely as sh
from shapely.geometry import shape

def build(raster, boundaries, output):
    with open('data/tourism_visitors_2568.csv',encoding='utf8') as f:
        names={r['name_en']:r['province'] for r in csv.DictReader(f)}
    names.update({'Bangkok Metropolis':'กรุงเทพมหานคร','Phangnga':'พังงา','Amnat Charoen':'อำนาจเจริญ'})
    with Image.open(raster) as im:
        pop=np.array(im)
        dx,dy,_=im.tag_v2[33550]
        west,north=im.tag_v2[33922][3:5]
    x=west+(np.arange(pop.shape[1])+.5)*dx
    y=north-(np.arange(pop.shape[0])+.5)*dy
    zones=np.zeros(pop.shape,dtype=np.uint8)
    labels=['']
    for row in json.loads(Path(boundaries).read_text(encoding='utf8'))['features']:
        g=shape(row['geometry'])
        a,b,c,d=g.bounds
        ix=np.ix_((y>=b)&(y<=d),(x>=a)&(x<=c))
        mask=sh.contains_xy(g,x[ix[1]],y[ix[0]])
        zones[ix]=np.where(mask,len(labels),zones[ix])
        labels.append(names[row['properties']['name']])
    assert len(set(labels))==78
    pop[(zones==0)|(pop<0)]=0
    assert all(np.bincount(zones.ravel(),weights=pop.ravel())[1:]>0)
    print(pop.sum(),pop.max())
    np.savez_compressed(output,x=x,y=y,weights=pop,labels=labels,zones=zones)

if __name__=='__main__':
    import sys
    build(*sys.argv[1:])
