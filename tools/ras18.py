"""Read original EX1 and Mixed Flow HDF outputs. Run only against copies."""
import csv,io,sys,subprocess,tempfile,hashlib,json
from pathlib import Path
import h5py,numpy as np
ft=.3048
def metric(x):
    if not np.isfinite(x).all():raise ValueError('nonfinite')
    return dict(count=x.size,mae=float(abs(x).mean()),rmse=float(np.sqrt((x*x).mean())),maximum=float(abs(x).max()))
def run(*args,data=None):
    return subprocess.run(args,input=data,capture_output=True,text=True,check=True).stdout
def rows(text):return list(csv.DictReader(io.StringIO(text),delimiter='\t'))
def benchmark(ex,mixed,dest):
    dest.mkdir(parents=True,exist_ok=True)
    report={'sha256':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in [ex,mixed,mixed.with_name('MixedFlow.g01'),mixed.with_name('MixedFlow.u01')]}}
    with tempfile.TemporaryDirectory() as t,h5py.File(ex) as f:
        db=Path(t)/'test.db'
        run('build/hydro.exe','import','fixtures/RAS/EX1/raw',db)
        sim=rows(run('build/hydro.exe','steady',db))
        g=f['Results/Steady/Output']
        ref=g['Output Blocks/Base Output/Steady Profiles']
        def key(r):return tuple(v.decode().strip() for v in list(r)[:3])
        original={(p.decode().strip(),*key(a)):float(z)*ft for p,line in zip(ref['Profile Names'],ref['Cross Sections/Water Surface']) for a,z in zip(g['Geometry Info/Cross Section Attributes'],line)}
        errors=[]
        for r in sim:
            z=original[tuple(r[k] for k in ['profile','river','reach','station'])]
            errors.append(float(r['stage_m'])-z)
            r.update(ras_m=z,error_m=errors[-1])
        if len(errors)!=30:raise ValueError('EX1')
        report['EX1_m']=metric(np.array(errors))
        with (dest/'steady.csv').open('w',newline='') as file:
            w=csv.DictWriter(file,fieldnames=list(sim[0]));w.writeheader();w.writerows(sim)
    print(report,flush=True)
    with h5py.File(mixed) as f:
        g=f['Results/Unsteady/Output/Output Blocks/Base Output/Unsteady Time Series/Cross Sections']
        stage=g['Water Surface'][:].astype(float)*ft
        flow=g['Flow'][:].astype(float)*ft**3
        ids=[r[2].decode().strip() for r in g['Cross Section Attributes']]
    geo=mixed.with_name('MixedFlow.g01').read_text().split('Type RM Length L Ch R =')[1:]
    u=mixed.with_name('MixedFlow.u01').read_text()
    def boundary(name):
        part=u.split(name+' Hydrograph=')[1].split('DSS Path=')[0].split()
        if len(part)!=101 or part[0]!='100':raise ValueError(name)
        return np.array(part[1:97],float)
    q=boundary('Flow')*ft**3;z=boundary('Stage')*ft
    if stage.shape!=(96,153) or len(geo)!=153 or not np.allclose(q,flow[:,0],atol=.001) or not np.allclose(z,stage[:,-1],atol=.002):raise ValueError('boundary')
    data=['95 3600 1','-1 6.096 153']
    box=dest.name in ('M19','M20')
    modern=dest.name=='M20'
    if box:
        plan=dict(line.strip().split('=',1) for line in mixed.with_name('MixedFlow.p02').read_text().splitlines() if '=' in line)
        if plan['UNET Froude Reduction']!='True' or plan['Computation Interval']!='30SEC':raise ValueError('plan settings')
        data=[f"95 3600 1 120 {plan['UNET Froude Limit'].strip()} {plan['UNET Froude Power'].strip()} {1.32 if modern else 1.3}",'-1 153']
    lengths=[float(a.splitlines()[0].split(',')[3])*ft for a in geo[:-1]]
    for j,a in enumerate(geo):
        p=list(map(float,a.split('#Sta/Elev=')[1].splitlines()[1].split()))
        if ids[j]!=a.split(',')[1].strip() or p[0::2]!=[0,0,20,20] or p[3]!=p[5] or '.015' not in a.split('#Mann=')[1].splitlines()[1]:raise ValueError(j)
        bed=p[3]*ft
        dx=((lengths[j-1] if j else 0)+(lengths[j] if j<152 else 0))/2
        if box:data.append(f'{lengths[j] if j<152 else 0} {bed} .015 6.096 {stage[0,j]} {flow[0,j]}')
        else:data.append(f'{dx} {bed} .015 {stage[0,j]-bed} {flow[0,j]}')
    data.extend(f'{a} {b}' for a,b in zip(q,z))
    (dest/('box.in' if box else 'wave.in')).write_text('\n'.join(data))
    proc=subprocess.run(['build/dynamic1d.exe','box20' if modern else 'box' if box else 'wave'],input='\n'.join(data),text=True,stdout=subprocess.PIPE,check=True)
    sim=rows(proc.stdout)
    for name,ref in [('stage_m',stage),('Q_m3s',flow)]:
        pred=np.array([float(r[name]) for r in sim]).reshape(95,153)
        report[name]=metric((pred-ref[1:])[:,1:-1])
        if box:
            err=abs(pred-ref[1:])[:,1:-1]
            i,j=np.unravel_index(err.argmax(),err.shape)
            report[name].update(hour=int(i+1),cell=int(j+1),old_hotspot=float(err[49,19]))
        for r,v in zip(sim,ref[1:].flat):r['ras_'+name]=v
    with (dest/'wave.csv').open('w',newline='') as file:
        w=csv.DictWriter(file,fieldnames=list(sim[0]));w.writeheader();w.writerows(sim)
    (dest/'metrics.json').write_text(json.dumps(report,indent=2))
    print(report)
if __name__=='__main__':benchmark(*map(Path,sys.argv[1:]))

