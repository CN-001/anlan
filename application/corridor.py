from application.vault import staging
"""Muncie P01. Compile from geometry and forcing only. Never interpolate a reference into initial conditions."""
from application.reach219 import compile_model
from application.section218 import EXE,geometry
from domain.project import ROOT,digest
from pathlib import Path
import numpy as np,h5py,tempfile,json,subprocess,io,hashlib

def compile_reach(m,p,ramp=1):
    folder=ROOT/'samples/forcing219'
    inputs=json.loads((folder/'inputs.json').read_text())
    if any(digest(folder/k)!=v for k,v in inputs.items()):raise ValueError('边界条件文件已变化')
    edits={}
    for i in range(len(m.rs)):
        n=p.load(m.uid(i),None)
        if n is not None:edits[i]=(geometry(p,m,i).tolist(),n)
    with h5py.File(m.source) as f:
        text,_,_=compile_model(f['Geometry'],folder,edits,ramp=ramp)
    return text.encode('ascii')

def decode(raw):
    x=np.loadtxt(io.BytesIO(raw),delimiter='\t',skiprows=1,usecols=(0,2,3,4,7,9,30,45,46))
    if x.shape!=(324*61,9) or not np.isfinite(x).all():raise ValueError('非恒定流输出异常')
    x=x.reshape(324,61,9)
    if not np.all(x[:,:,0]==300*np.arange(1,325)[:,None]) or not np.all(x[:,:,1]==np.arange(61)):raise ValueError('时间或断面索引不匹配')
    return dict(stage_m=x[36:,:,2],flow_m3s=x[36:,:,3],balance_m3=x[36:,0,4],retries=x[:,0,5],sa159_m=x[36:,0,6],sc180=x[36:,0,7],sc181=x[36:,0,8])

def score(data,truth):
    scores={}
    for k in ('stage_m','flow_m3s'):
        ref=truth[k]
        if ref.shape!=(289,61) or not np.isfinite(ref).all():raise ValueError('原版结果不匹配')
        d=np.abs(data[k]-ref[1:])
        i,j=np.unravel_index(d.argmax(),d.shape)
        scores[k]=dict(mae=float(d.mean()),maximum=float(d.max()),section=int(j+1),minute=int((i+1)*5),peak=float(abs(data[k].max(0)-ref[1:].max(0)).max()))
    return scores

def save(p,m,v,raw,payload,engine,ramp=1):
    if v!=p.version or digest(EXE)!=engine or payload!=compile_reach(m,p,ramp):raise ValueError('输入已变化，结果未发布')
    data=decode(raw)
    with staging(p.vault.root) as td:
        file=Path(td)/'reach.h5'
        with h5py.File(file,'w') as f:
            f.attrs.update(database=p.meta['files']['project.sqlite'],source=p.key,engine=engine,mode='sub212',ramp=ramp,input_sha=hashlib.sha256(payload).hexdigest(),parent=v)
            f['input']=np.bytes_(payload);f['station']=np.asarray(m.rs,dtype='S');f['end_s']=np.arange(1,289)*300
            for k,val in data.items():f.create_dataset(k,data=val,compression='gzip',fletcher32=True)
        with h5py.File(file) as f:
            for k,val in data.items():
                if not np.array_equal(val,f[k][:]):raise ValueError('计算快照不一致')
        p.version,p.meta=p.vault.publish(v,p.meta,{'reach.h5':file})

def read(m,p):
    key=p.meta['files'].get('reach.h5')
    if not key:return None
    with h5py.File(p.vault.path(key)) as f:
        if f.attrs['database']!=p.meta['files']['project.sqlite'] or f.attrs['source']!=p.key:return None
        if list(f['station'].asstr()[:])!=list(m.rs):raise ValueError('断面顺序变化')
        return {'ramp':int(f.attrs['ramp'])}|{k:f[k][:] for k in ('stage_m','flow_m3s','balance_m3','retries')}

def compute(payload):
    return subprocess.run([EXE,'sub212'],input=payload,capture_output=True,timeout=300,check=True,creationflags=subprocess.CREATE_NO_WINDOW).stdout


