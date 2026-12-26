"""Original RAS frame 0 initializes the solver. All later results are held apart."""
import csv,io,sys,subprocess,json,math
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'extensions/M19/S07/H19'
DEST=ROOT/'build/M21'
ft=.3048
def levee_profile(points,block):
    if 'Levee=' not in block:return points
    params=block.split('Levee=')[1].splitlines()[0].split(',')
    for offset,left in ((0,True),(3,False)):
        if int(params[offset])==0:continue
        x=float(params[offset+1])
        cut=[]
        for a,b in zip(points,points[1:]):
            cut.append(a)
            if a[0]<x<b[0]:cut.append((x,a[1]+(b[1]-a[1])*(x-a[0])/(b[0]-a[0])))
        cut.append(points[-1])
        crest=float(params[offset+2]) if params[offset+2] else max(z for u,z in cut if u==x)
        # Connected storage above crest only. No assumed volume below a disconnected levee.
        out=[]
        for a,b in zip(cut,cut[1:]):
            if (b[0]<=x if left else a[0]>=x):
                segment=[(a[0],max(a[1],crest))]
                if (a[1]-crest)*(b[1]-crest)<0:
                    segment.append((a[0]+(crest-a[1])*(b[0]-a[0])/(b[1]-a[1]),crest))
                segment.append((b[0],max(b[1],crest)))
            else:segment=[a,b]
            for point in segment:
                if not out or point!=out[-1]:out.append(point)
        points=out
    return points

def prepare(m,mode):
    geo=m['geometry'];ref=m['series'][mode];bc=m['event_conditions'][mode]
    if len(geo)!=177 or len(bc['flow_hydrograph'])!=102:raise ValueError('frame dimensions')
    blocks=m.get('blocks',['']*len(geo))
    lines=['101 3600 1 30 '+('1.6 7 1.32' if mode=='mixed' else '0 10 1.32'),'-1 177']
    for i,g in enumerate(geo):
        pts=levee_profile(g['points_ft'],blocks[i]);zones=g['n_zones']
        row=[g['len_channel_ft']*ft if i<176 else 0,min(y for _,y in pts)*ft,g['n_main'],0,ref['wse_ft'][0][i]*ft,ref['flow_cfs'][0][i]*ft**3,len(pts)]
        for x,y in pts:row.extend([x*ft,y*ft])
        row.extend([1,len(zones)])
        for x,n in zones:row.extend([x*ft,n])
        lines.append(' '.join(map(str,row)))
    rc=bc['rating_curve']
    lines.append(str(len(rc))+' '+' '.join(f'{h*ft} {q*ft**3}' for h,q in rc))
    for i,(t,q) in enumerate(bc['flow_hydrograph']):
        if abs(t*24-i)>.001:raise ValueError('hydrograph timing')
        lines.append(f'{q*ft**3} 0')
    return '\n'.join(lines)
def compare(m,mode):
    data=prepare(m,mode)
    (DEST/(mode+'.in')).write_text(data)
    p=subprocess.run([ROOT/'build/dynamic1d.exe','box21'],input=data,text=True,capture_output=True,timeout=300)
    if p.returncode:raise RuntimeError(p.stderr)
    rows=list(csv.DictReader(io.StringIO(p.stdout),delimiter='\t'))
    if len(rows)!=101*177:raise ValueError('incomplete')
    result={}
    for k,name,factor in [('stage_m','wse_ft',ft),('Q_m3s','flow_cfs',ft**3)]:
        errors=[]
        for j,r in enumerate(rows):
            t,i=divmod(j,177)
            if int(r['cell'])!=i or int(r['end_s'])!=3600*(t+1):raise ValueError('alignment')
            r['ras_'+k]=m['series'][mode][name][t+1][i]*factor
            errors.append(abs(float(r[k])-r['ras_'+k]))
        h,i=divmod(errors.index(max(errors)),177)
        result[k]=dict(mae=sum(errors)/len(errors),rmse=math.sqrt(sum(x*x for x in errors)/len(errors)),maximum=max(errors),hour=h+1,cell=i)
    result.update(points=len(rows),retries=sum(int(r['retries']) for r in rows[::177]),extended=sum(int(r['extended']) for r in rows),balance=max(abs(float(r['balance_m3'])) for r in rows))
    with (DEST/(mode+'.csv')).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    print(mode,result,flush=True)
    return result
if __name__=='__main__':
    DEST.mkdir(exist_ok=True)
    ref=SOURCE/'reference'
    if '--original' in sys.argv:
        import site,os,tempfile
        site.addsitedir(str(ROOT/'build/hdf'))
        sys.path.insert(0,str(SOURCE))
        import main as original
        ref=Path(tempfile.mkdtemp(dir=DEST,prefix='ras_'))
        original.run_original(ref)
    model=json.loads((ref/'model.json').read_text())
    print('Reference',ref,model['summaries'],flush=True)
    import importlib.util
    spec=importlib.util.spec_from_file_location('source19',SOURCE/'main.py')
    h=importlib.util.module_from_spec(spec);spec.loader.exec_module(h)
    g03=h.SOURCE_DIR/(h.SOURCE_PROJECT+'.g03')
    model['blocks']=g03.read_text('latin1').split('Type RM Length L Ch R =')[1:]
    if len(model['blocks'])!=177:raise ValueError('station count')
    for b,g in zip(model['blocks'],model['geometry']):
        if b.split(',')[1].strip()!=g['station']:raise ValueError('station order')
    results={}
    for mode in ('subcritical','mixed'):
        try:results[mode]=compare(model,mode)
        except RuntimeError as e:print(mode,e,flush=True)
    if len(results)!=2:sys.exit(1)
    (DEST/'metrics.json').write_text(json.dumps(results,indent=2))
