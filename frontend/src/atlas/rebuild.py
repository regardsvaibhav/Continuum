"""Rebuild offline map assets from pinned public numeric and vector datasets.

Usage from this repository root: python frontend/src/atlas/rebuild.py infra/build/atlas-input
See SOURCES.md for download URLs and build-only dependencies.
"""
import hashlib
import json
import math
from pathlib import Path
import struct
import sys
import zlib

import h5py
import numpy as np
import pyarrow.parquet as pq
import shapefile as sf
import shapely as sh
from scipy.ndimage import map_coordinates
from scipy.ndimage import gaussian_filter
from shapely.geometry import shape

target=Path(__file__).resolve().parent
repo=target.parents[2]
root=Path(sys.argv[1])
sys.path.insert(0,str(repo/'backend'))
from continuum.compact import overview  # noqa: E402

def verify(name,digest):
    f=root/name
    assert hashlib.sha256(f.read_bytes()).hexdigest()==digest
    return str(f)

def projected(lon,lat):
    return (round((lon-60)*256),round(-math.degrees(math.asinh(math.tan(math.radians(lat))))*256))

def line(coords,closed):
    points=[]
    for x,y in coords:
        p=projected(x,y)
        if not points or points[-1]!=p:
            points.append(p)
    if closed and len(points)>1 and points[0]==points[-1]:
        points.pop()
    if len(points)<(3 if closed else 2):
        return ''
    data=['M%d %d'%points[0],'l']
    for a,b in zip(points,points[1:]):
        dx,dy=b[0]-a[0],b[1]-a[1]
        data.extend(('%d'%dx,'%d'%dy))
    return ' '.join(data).replace(' -','-').replace(' l ','l')+('z' if closed else '')

def polys(geom,limit):
    result=[]
    for p in sh.get_parts(geom):
        if p.area>limit and p.geom_type=='Polygon':
            result.append(line(p.exterior.coords,True))
            for ring in p.interiors:
                if sh.Polygon(ring).area>limit:
                    result.append(line(ring.coords,True))
    return ''.join(result)

def build_paths():
    india=verify('LGD_States.parquet','b5be0db108c284d994e4fbf763ec34407a1155098206c61cce6dfcaffdda3813')
    features=sorted(pq.read_table(india).to_pylist(),key=lambda g:g['State_LGD'])
    states=[str(s['State_LGD']) for s in features]
    assert set(states)=={s['stateCode'] for s in overview()['states']}
    polygons=[sh.from_wkb(r['geometry']) for r in features]
    polygons=[sh.union_all([p for p in sh.get_parts(sh.make_valid(g)) if p.area>0.00018]) for g in polygons]
    print('Cleaning state and UT coverage',flush=True)
    simplified=sh.coverage_simplify(polygons,0.031)
    country=sh.union_all(sh.make_valid(simplified))
    paths={k:polys(v,0.00001) for k,v in zip(states,simplified)}
    assert all(paths.values())
    file={'states':paths,'border':polys(country,0.0001)}
    bounds=(21,-12,145,55)
    clip=sh.box(*bounds)
    context=[]
    with sf.Reader(verify('countries.zip','ce1ac7036499a0edd641fbc093cd209a98f96a49d2eca8480aaacad35138a7f6')) as src:
        for rec in src.iterShapeRecords(bbox=bounds):
            if rec.record['ADM0_A3']=='IND':
                continue
            geo=shape(rec.shape.__geo_interface__)
            for p in sh.get_parts(geo):
                if p.area>0.08 and p.intersects(clip):
                    x=sh.clip_by_rect(p,*bounds)
                    context.append(polys(x.simplify(0.08),0.07))
    file['region']=''.join(context)
    rivers=[]
    with sf.Reader(verify('rivers.zip','ded71b01870855ccfe19b51f2ec14c9bb48fae23c0e9f3c11974d426433b5c38')) as src:
        for rec in src.iterShapeRecords(bbox=bounds):
            geo=shape(rec.shape.__geo_interface__)
            if rec.record['scalerank']>7 or geo.length<0.65:
                continue
            for p in sh.get_parts(sh.clip_by_rect(geo,*bounds)):
                if p.length>0.1:rivers.append(line(p.simplify(0.06).coords,False))
    file['rivers']=''.join(rivers)
    print('Source path sizes',{k:len(str(v)) for k,v in file.items()})
    (target/'basemap.json').write_text(json.dumps(file,indent=2)+'\n')

def build_relief():
    f=root/'terrain.grd'
    assert hashlib.sha256(f.read_bytes()).hexdigest()=='19dd7d422c2e2712d17199fea9488b1e72c9eb76929bd48091fd01de11b3992f'
    with h5py.File(f,'r') as grid:
        heights=grid['z'][850:1410,2190:3060].astype(float)*0.5
    x=np.arange(40.05,125,0.1)
    y=np.arange(51.95,-4,-.1)
    lat=np.degrees(np.arctan(np.sinh(np.radians(y))))
    i,j=np.meshgrid((lat+5)*10,(x-39)*10,indexing='ij')
    height=map_coordinates(heights,[i,j],order=1).clip(min=0)
    dy,dx=np.gradient(height)
    slope=(dy+dx)
    large=height-gaussian_filter(height,4.8)
    light=(np.abs(slope)*.36+slope*.64+large*.15+height*.008).clip(min=0)
    q=np.round(15*np.tanh(light/290)).astype(np.uint8)
    # Feather the tile beyond the supported navigation area.
    h,w=q.shape
    fade=np.minimum(np.minimum(np.arange(w),np.arange(w)[::-1])[None,:],np.minimum(np.arange(h),np.arange(h)[::-1])[:,None])
    q=(q*np.clip(fade/40,0,1)).astype(np.uint8)
    dat=b''.join(b'\0'+row.tobytes() for row in q)
    def chunk(tag,payload):
        return struct.pack('>I',len(payload))+tag+payload+struct.pack('>I',zlib.crc32(tag+payload))
    png=(b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,8,3,0,0,0))
         +chunk(b'PLTE',bytes([47,80,106]*16))+chunk(b'tRNS',bytes(range(0,256,17)))
         +chunk(b'IDAT',zlib.compress(dat,9))+chunk(b'IEND',b''))
    print(w,h,len(png))
    (target/'relief.png').write_bytes(png)

if __name__ == "__main__":
    build_paths()
    build_relief()
