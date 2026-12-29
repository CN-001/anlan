"""Reimport from native files, validate axes against independent export, retain provenance."""
from application.vault import Vault,staging
from domain.project import ROOT,digest
from adapters.dss218 import call
import json,numpy as np,h5py
from pathlib import Path

def ingest(folder,root=ROOT):
    folder=Path(folder)
    report=json.loads((folder/'report.json').read_text())
    if report.get('native')!='recomputed':raise ValueError('缺少原版复算证据')
    ras=report['field']=='n'
    name='Muncie' if ras else 'Castro'
    vault=Vault(root/'exchange'/name)
    version,_=vault.current()
    with staging(vault.root) as tmp:
        fpath=tmp/'original.h5'
        changes={'report.json':folder/'report.json','results.h5':fpath}
        with h5py.File(fpath,'w') as h:
            h.attrs.update(name=name,parameter=report['field'],before=report['before'],after=report['after'],object=report['object'])
            for tag in ('baseline','modified'):
                src=(folder/report[tag]['file']).resolve()
                if not src.is_relative_to(folder.resolve()) or digest(src)!=report[tag]['sha256']:raise ValueError('原版文件校验失败')
                changes[tag+src.suffix]=src
                if ras:
                    with h5py.File(src) as f:
                        t=f['Results/Unsteady/Output/Output Blocks/Base Output/Unsteady Time Series']
                        keys=[x[2].decode() for x in f['Geometry/Cross Sections/Attributes']]
                        times=t['Time'][:].astype(float)*86400
                        if keys!=report['axes'][0] or not np.allclose(times,np.arange(289)*300,atol=.01,rtol=0):raise ValueError('河站或时间轴变化')
                        data=dict(stage_m=t['Cross Sections/Water Surface'][:].astype(float)*.3048,flow_m3s=t['Cross Sections/Flow'][:].astype(float)*.3048**3)
                else:
                    r=call('read',src,'//REACH-2/FLOW//5MIN/RUN:CURRENT/','1973-01-16T03:00','1973-01-16T12:55')
                    if [r['start'],r['minutes']]!=report['axes'] or r['units']!='CFS':raise ValueError('DSS 时间或单位不符')
                    data=dict(flow_m3s=np.array(r['values'],float)*.3048**3)
                with np.load(folder/(tag+'.npz')) as verified:
                    for k,a in data.items():
                        if not np.isfinite(a).all() or not np.array_equal(a,verified[k]):raise ValueError('回迁数值不符')
                        h.create_dataset(tag+'/'+k,data=a,compression='gzip',fletcher32=True)
            h['time_s']=np.arange(289 if ras else 120)*300
            if ras:h['station']=np.asarray(keys,dtype='S')
            else:h.attrs['start']=r['start']
        return vault.publish(version,dict(schema=219,kind=name),changes)[0]

def results(name,root=ROOT):
    d=root/'exchange'/name
    if not (d/'catalog.sqlite').exists():return None
    vault=Vault(d);_,meta=vault.current()
    with h5py.File(vault.path(meta['files']['results.h5'])) as f:
        return dict(axes=f['time_s'][:],station=list(f['station'].asstr()[:]) if 'station' in f else None,
                    original={tag:{k:x[:] for k,x in f[tag].items()} for tag in ('baseline','modified')},attrs=dict(f.attrs))

