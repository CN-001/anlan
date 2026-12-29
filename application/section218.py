from application.vault import staging
"""Single-section SI hydraulic recomputation. No unsteady boundary assumptions."""
import csv,io,json,math,subprocess,tempfile,shutil,sqlite3
from pathlib import Path
from contextlib import closing
import h5py,numpy as np
from domain.hydraulics import table_input
from domain.project import ROOT,digest
from application.studio_store import readonly

EXE=ROOT/'build/dynamic1d.exe'
FIELDS=('stage_m','area_m2','perimeter_m','K')
def inputs(m,i):
    with h5py.File(m.source) as f:
        g=f['Geometry/Cross Sections']
        k,n=g["Manning's n Info"][i][:2]
        banks=g["Manning's n Values"][k:k+n,0].astype(float)*.3048
        k,n=g['Hyd Property Tables/XSEC Info'][i][:2]
        d=g['Hyd Property Tables/XSEC Value']
        if [d.attrs['Variables'][j][0] for j in (0,2,8)]!=[b'Elevation',b'Area Chan',b'Conv Chan']:raise ValueError('未知原版属性表')
        a=d[k:k+n].astype(float)
        ref=np.column_stack((a[:,0]*.3048,a[:,1:4].sum(1)*.3048**2,a[:,10:13].sum(1)*.3048,a[:,7:10].sum(1)*.3048**3))
        first,count=g['Ineffective Info'][i]
        limits=[]
        if count:
            lo,hi,z,permanent=g['Ineffective Blocks'][first]
            start,end=m.profiles[i][[0,-1],0]
            if count!=1 or abs(float(hi)*.3048-end)>.004:raise ValueError('不支持内部无效流区')
            limits=[0,start,-1e6,0,float(lo)*.3048,float(z)*.3048,int(permanent)]
        return banks,ref,limits

def prepare(points,banks,rough,stages,limits):
    points=np.array(points,float)
    if not np.isfinite(points).all() or np.any(np.diff(points[:,0])<0) or len(rough)!=3 or not all(math.isfinite(n) and n>0 for n in rough):raise ValueError('断面或分区参数无效')
    zones=[]
    for j,x in enumerate(banks):
        if j+1<len(banks) and x==banks[j+1]:continue
        if x==points[-1,0]:continue
        zones.append((float(x),rough[j]))
    shape=dict(points=points.tolist(),walls=True,zones=zones,limits=limits)
    data=table_input([shape]*len(stages),stages,1,1)
    if banks[1]>=banks[2]:raise ValueError('主槽宽度为零')
    rows=data.splitlines()
    channel=next(i for i,(x,n) in enumerate(zones) if x==banks[1])
    for j in range(1,len(rows)):
        fields=rows[j].split()
        fields.insert(4+2*len(points)+2*len(zones),str(channel))
        rows[j]=' '.join(fields)
    data='\n'.join(rows)+'\n'
    return data.encode('ascii')

def parse(raw,ref):
    rows=list(csv.DictReader(io.StringIO(raw.decode('ascii')),delimiter='\t'))
    values=np.array([[float(r[k]) for k in FIELDS] for r in rows])
    if values.shape!=ref.shape or not np.isfinite(values).all() or not np.allclose(values[:,0],ref[:,0],atol=1e-9,rtol=0):raise ValueError('结果行数、水位或数值异常')
    return values

def calculate(m,i,rough,points):
    banks,ref,ignored=inputs(m,i)
    payload=prepare(points,banks,rough,ref[:,0],ignored)
    result=subprocess.run([EXE,'htab219'],input=payload,capture_output=True,timeout=30,creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode:raise ValueError(result.stderr.decode(errors='replace'))
    return parse(result.stdout,ref),ref,int(bool(ignored))

def geometry(p,m,i):
    uid=p.aliases[m.uid(i)]
    with closing(readonly(p.db)) as c:
        if c.execute("select 1 from sqlite_master where name='profiles'").fetchone():
            row=c.execute('select points from profiles where uid=?',(uid,)).fetchone()
            if row:return np.array(json.loads(row[0]),float)
    return m.profiles[i].copy()

def commit(p,m,i,rough,points,expected,values,ref,ignored):
    if p.version!=expected or digest(p.db)!=p.meta['files']['project.sqlite']:raise ValueError('版本变化，取消发布')
    uid=p.aliases[m.uid(i)]
    with staging(p.vault.root) as td:
        db=Path(td)/'project.sqlite';snap=Path(td)/'computed.h5'
        shutil.copyfile(p.db,db)
        with closing(sqlite3.connect(db)) as c,c:
            c.execute('create table if not exists profiles(uid text primary key,points text)')
            c.execute('insert or replace into profiles values(?,?)',(uid,json.dumps(points.tolist(),allow_nan=False)))
            c.execute('insert into revisions(source,object_id,values_json) values(?,?,?)',(p.key,uid,json.dumps(rough,allow_nan=False)))
        with h5py.File(snap,'w') as f:
            f.attrs.update(section=uid,source=p.key,parent=expected,engine=digest(EXE),mode='htab219',columns=','.join(FIELDS),modeled_blocks=ignored)
            for key,a in dict(roughness=rough,points=points,computed=values,reference=ref).items():f[key]=a
        with h5py.File(snap) as f:
            if not np.array_equal(f['computed'][:],values):raise ValueError('快照写回失败')
        p.version,p.meta=p.vault.publish(expected,p.meta,{'project.sqlite':db,'calc-'+uid+'.h5':snap})
        p.db=p.vault.path(p.meta['files']['project.sqlite'])

