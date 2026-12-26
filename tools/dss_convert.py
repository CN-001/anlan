"""Isolated DSS6/7 exchange. Publish only after reopening and verifying."""
import datetime as dt
import json, math, os, shutil, sys, tempfile
from pathlib import Path
from dss_bridge import lib, step, stamp, read, MISSING, observation

import numpy as np

def grid(h,path):
    g=lib.SpatialGridStruct()
    h.read_grid(path,g,0)
    if not 0<g.rows()*g.cols()<=25000000:
        raise ValueError('invalid grid dimensions')
    g=lib.SpatialGridStruct()
    h.read_grid(path,g,1)
    return g

def cells(g):
    return np.asarray(g._get_mview()).reshape(g.rows(),g.cols())

PD_FIELDS=('independent_units','dependent_units','independent_type','dependent_type')

def paired(h,path):
    g=h.read_pd(path)
    if not 0<g.data_no()*g.curve_no()<=5000000:
        raise ValueError('paired dimensions')
    x,y,labels=g.get_data()
    x=np.asarray(x).flatten()
    y=np.asarray(y).reshape(g.curve_no(),g.data_no()).copy()
    if x.size!=g.data_no() or not np.isfinite(x).all() or not np.isfinite(y).all():
        raise ValueError('paired values')
    return x,y,list(labels),[getattr(g,k) for k in PD_FIELDS]

def put_paired(out,path,data):
    x,y,labels,meta=data
    t=lib.PairedDataContainer()
    t.pathname=path
    t.independent_axis=x.astype('f')
    t.curves=y.astype('f')
    t.curve_no,t.data_no=y.shape
    t.labels_list=labels or ['']*t.curve_no
    for k,v in zip(PD_FIELDS,meta):
        setattr(t,k,v)
    if out.put_pd(t):
        raise ValueError('paired store')

EPOCH=dt.datetime(1899,12,31)

def events(h,path,start,end):
    s=h.read_window(path,*stamp(start),*stamp(end),0,2)
    if s.empty or not 0<len(s.values)<=25000:
        raise ValueError('invalid event count')
    times=list(s.pytimes)
    if len(times)!=len(s.values) or any(t<start or t>end or t.second or t.microsecond for t in times):
        raise ValueError('expected whole minutes inside the window')
    ticks=[int((t-EPOCH).total_seconds()//60) for t in times]
    if any(abs(t)>=2**31 for t in ticks) or any(a>=b for a,b in zip(ticks,ticks[1:])):
        raise ValueError('event order or date range')
    values=[observation(v) for v in s.values]
    if None in values:raise ValueError('missing irregular value')
    return ticks,values,s.units,s.type

def put_events(out,path,record):
    ticks,values,units,kind=record
    t=lib.TimeSeriesContainer()
    t.pathname=path
    t.units=units
    t.type=kind
    t.interval=-1
    t.numberValues=len(values)
    t.values=values
    t.granularity=60
    t.times=ticks
    out.put(t)

def plan(manifest,version):
    if manifest.stat().st_size>1048576:
        raise ValueError('list too large')
    rows=[]
    keys=set()
    for line in manifest.read_text('utf-8-sig').splitlines():
        fields=line.split('\t')
        if len(fields)==3 and (fields[0]=='paired' or (fields[0]=='grid' and version==7)):
            kind,source,path=fields
            if not path.isascii() or path.count('/')!=7 or not path.startswith('/') or not path.endswith('/') or len(path)>390 or path.upper() in keys or len(rows)>=512:
                raise ValueError('invalid path or duplicate')
            keys.add(path.upper())
            rows.append(((manifest.parent/source).resolve(strict=True),path,kind,None))
            continue
        kind,source,path,start,end=fields
        if kind not in ('regular','events') or len(path)>390 or path.upper() in keys or len(rows)>=512:
            raise ValueError('unsupported or duplicate record')
        if kind=='regular':
            step(path)
        else:
            parts=path.upper().split('/')
            if len(parts)!=8 or not path.isascii() or parts[0] or parts[7] or parts[4] or not parts[5].startswith('IR-'):
                raise ValueError('invalid events pathname')
        keys.add(path.upper())
        a,b=(dt.datetime.strptime(t,'%Y-%m-%dT%H:%M') for t in (start,end))
        if b<a:raise ValueError('reversed window')
        rows.append(((manifest.parent/source).resolve(strict=True),path,a,b))
    if not rows:
        raise ValueError('empty plan')
    return rows

def convert(manifest,version,output):
    if version not in (6,7) or os.path.lexists(output):
        raise ValueError('expected 6 or 7 and unused output')
    rows=plan(manifest,version)
    report=[]
    with tempfile.TemporaryDirectory() as tmp:
        dest=Path(tmp)/'result.dss'
        copies={}
        for src,*_ in rows:
            if src not in copies:
                local=Path(tmp)/f'src{len(copies)}.dss'
                shutil.copyfile(src,local)
                with local.open('rb') as f:
                    header=f.read(17)
                    if header[:4]!=b'ZDSS' or header[16:] not in (b'6',b'7'):
                        raise ValueError('invalid DSS header')
                copies[src]=local
        with lib.Open(str(dest),version) as out:
            for src,path,a,b in rows:
                with lib.Open(str(copies[src])) as h:
                    if isinstance(a,dt.datetime) and path.upper().split('/')[5].startswith('IR-'):
                        put_events(out,path,events(h,path,a,b))
                        continue
                    if a=='paired':
                        put_paired(out,path,paired(h,path))
                        continue
                    if a=='grid':
                        g=grid(h,path)
                        if out.put_grid(path,cells(g).copy(),g.nodata,g.stats(),g.profile):
                            raise ValueError('grid store')
                        continue
                    r=read(h,path,a,b)
                if all(x is None for x in r['values']):
                    raise ValueError('empty window')
                t=lib.TimeSeriesContainer()
                t.pathname=path
                t.startDateTime=' '.join(stamp(a))
                t.interval=step(path)
                t.numberValues=len(r['values'])
                t.units=r['units']
                t.type=r['type']
                t.values=[MISSING if x is None else x for x in r['values']]
                out.put(t)
        with lib.Open(str(dest)) as out:
            if out.version!=version:
                raise ValueError('wrong target version')
            for src,path,a,b in rows:
                with lib.Open(str(copies[src])) as h:
                    if isinstance(a,dt.datetime) and path.upper().split('/')[5].startswith('IR-'):
                        ticks,values,units,kind=events(h,path,a,b)
                        back,v,u,k=events(out,path,a,b)
                        if ticks!=back or units!=u or kind!=k or not np.allclose(values,v,rtol=1e-6,atol=0):
                            raise ValueError('event roundtrip mismatch')
                        report.append(dict(path=path,source=h.version,events=len(ticks),
                            max_abs_error=max(abs(x-y) for x,y in zip(values,v))))
                        continue
                    if a=='paired':
                        x,y,l,m=paired(h,path)
                        u,v,ll,mm=paired(out,path)
                        if (l!=ll or m!=mm or x.shape!=u.shape or y.shape!=v.shape or
                            not np.allclose(x,u,rtol=1e-6,atol=0) or not np.allclose(y,v,rtol=1e-6,atol=0)):
                            raise ValueError('paired roundtrip mismatch')
                        report.append(dict(path=path,source=h.version,points=x.size,curves=y.shape[0],
                            max_abs_error=float(max(np.max(abs(x-u)),np.max(abs(y-v))))))
                        continue
                    if a=='grid':
                        g,y=grid(h,path),grid(out,path)
                        if g.profile!=y.profile or g.nodata!=y.nodata or not np.array_equal(cells(g),cells(y)):
                            raise ValueError('grid mismatch')
                        report.append(dict(path=path,source=h.version,cells=g.rows()*g.cols(),profile_verified=True))
                        continue
                    r=read(h,path,a,b)
                back=read(out,path,a,b)
                if any(back[k]!=r[k] for k in ('units','type','minutes')) or not all(
                    (x is None and y is None) or (x is not None and y is not None and math.isclose(x,y,rel_tol=1e-6))
                    for x,y in zip(r['values'],back['values'])):
                    raise ValueError('roundtrip mismatch '+path)
                report.append(dict(path=path,source=r['version'],count=len(r['values']),
                    missing=r['values'].count(None),max_abs_error=max(abs(x-y) for x,y in zip(r['values'],back['values']) if x is not None)))
        with tempfile.TemporaryDirectory(dir=output.parent) as staging:
            staged=Path(staging)/'verified.dss'
            shutil.copyfile(dest,staged)
            os.link(staged,output)
    return dict(version=version,records=report,regular_fields=['local_time','values','units','type','interval'])

if __name__=='__main__':
    manifest,version,output=sys.argv[1:]
    fd=os.dup(1)
    os.dup2(2,1)
    result=convert(Path(manifest),int(version),Path(output))
    with os.fdopen(fd,'w',encoding='utf8') as stream:
        json.dump(result,stream,allow_nan=False)

