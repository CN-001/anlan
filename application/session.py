"""Open a validated local reference bundle. Publish its manifest last."""
from pathlib import Path
import os,tempfile,json,sqlite3
from contextlib import closing
import h5py,numpy as np,fiona
from domain.project import ROOT,Project,digest
from adapters.muncie import Muncie

def open_project(folder,samples=ROOT/"samples"):
    folder=Path(folder)
    folder.mkdir(exist_ok=True,parents=True)
    m=Muncie(folder,samples)
    project=Project(folder,m.source)
    ids=[m.uid(i) for i in range(len(m.rs))]
    if len(set(ids))!=len(ids) or m.h.shape!=m.q.shape or m.h.shape!=(len(m.times),len(ids)):
        raise ValueError("参考数据维度或断面 ID 异常")
    if not all(np.isfinite(x).all() for x in [m.h,m.q,m.times]) or not np.all(np.diff(m.times)>0):
        raise ValueError("参考值或时间轴异常")
    if len(m.rough)!=len(ids) or any(len(row)!=3 for row in m.rough):
        raise ValueError("当前预览仅支持三分区")
    with fiona.open(m.geo,layer='cross_sections') as src:
        if src.crs!=fiona.crs.CRS.from_wkt(m.crs) or len(src)!=len(ids) or any(a.properties['station']!=rs or not np.array_equal(a.geometry.coordinates,line) for a,rs,line in zip(src,m.rs,m.lines)):raise ValueError("空间索引与断面不一致")
    dem=digest(samples/'dem.tif')
    snapshot=folder/('reference-v1-'+project.key+'.h5')
    with tempfile.TemporaryDirectory(dir=folder) as td:
        tmp=Path(td)
        if not snapshot.exists():
            with h5py.File(tmp/'ref.h5','w') as f:
                f.attrs.update(source=project.key,kind='HEC-RAS reference')
                f['id']=np.array(ids,dtype='S')
                for name,array in [('elapsed_h',m.times),('stage_m',m.h),('flow_m3s',m.q)]:
                    f.create_dataset(name,data=array,compression='gzip',fletcher32=True)
            os.link(tmp/'ref.h5',snapshot)
        with h5py.File(snapshot) as f:
            if f.attrs['source']!=project.key or list(f['id'].asstr()[:])!=ids or any(not np.array_equal(f[k][:],a) for k,a in [('stage_m',m.h),('flow_m3s',m.q),('elapsed_h',m.times)]):
                raise ValueError("快照校验失败")
        payload=dict(schema=1,source=project.key,terrain=dem,database=project.db.name,files={p.name:digest(p) for p in (snapshot,m.geo)})
        marker=folder/'reference.json'
        if marker.exists() and json.loads(marker.read_text())!=payload:raise ValueError("参考包已变化，请独立迁移")
        (tmp/'manifest').write_text(json.dumps(payload,indent=2))
        os.replace(tmp/'manifest',marker)
    return m,project

