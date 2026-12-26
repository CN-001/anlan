"""Read a selected DSS6/7 storm and publish a new, verified event file."""
import argparse,csv,datetime as dt,io,json,math,os,shutil,subprocess,tempfile
from pathlib import Path
from dss_bridge import lib,read,stamp,root,step

def run(args):
    if os.path.lexists(args.output):raise FileExistsError(args.output)
    a,b=(dt.datetime.strptime(s,'%Y-%m-%dT%H:%M') for s in [args.start,args.end])
    interval=step(args.path)
    with tempfile.TemporaryDirectory() as folder:
        src=Path(folder)/'input.dss'
        dest=Path(folder)/'output.dss'
        shutil.copyfile(args.input,src)
        with src.open('rb') as f:
            h=f.read(17)
            if h[:4]!=b'ZDSS' or h[16:] not in (b'6',b'7'):raise ValueError('expected DSS')
        with lib.Open(str(src)) as db:
            rain=read(db,args.path,a,b)
        if rain['type']!='PER-CUM' or None in rain['values']:raise ValueError('expected complete incremental rainfall')
        # Delegate unit conversion to the same C++ registry as the solver.
        factor=float(subprocess.check_output([args.hydro,'convert','1',rain['units'],'MM'],text=True))
        cmd=[args.hydro,'runoff',str(interval*60),args.cn,args.ratio,args.area,args.lag]
        if args.route:
            cmd=[args.hydro,'event',str(interval*60),args.cn,args.ratio,args.area,args.lag,*args.route]
            if args.initial_constant:cmd.extend(args.initial_constant)
        elif args.initial_constant or args.couple:raise ValueError('route required')
        p=subprocess.run(cmd,input=''.join(f'{v*factor:.17g}\n' for v in rain['values']),capture_output=True,text=True,timeout=120)
        if p.returncode:raise ValueError(p.stderr.strip())
        rows=list(csv.DictReader(io.StringIO(p.stdout),delimiter='\t'))
        if not rows or len(rows)>100000:raise ValueError('result window')
        parts=args.path.split('/')
        records=[]
        fields=[('loss_mm','LOSS','MM','PER-CUM'),('excess_mm','PRECIP-EXCESS','MM','PER-CUM'),('flow_m3s','FLOW','CMS','PER-AVER')]
        if args.route:
            fields.extend([(k+'_m3s',k.upper(),'CMS','PER-AVER') for k in ('direct','base','inflow')])
        if args.dynamic:
            if not args.route or args.couple:raise ValueError('dynamic requires route alone')
            # SI rectangular network, one source. Other branches carry zero external inflow.
            cfg=json.loads(args.dynamic.read_text('utf8'))
            reaches=cfg['reaches']
            source=cfg['source']
            if type(source)!=int or not 0<=source<len(reaches):raise ValueError('source index')
            sinks=[i for i,r in enumerate(reaches) if r['downstream']==-1]
            if len(sinks)!=1:raise ValueError('one outlet required')
            engine=cfg.get('solver','mean')
            if engine not in ('mean','muscl-mean','box-mean'):raise ValueError('solver')
            lines=[f'{len(rows)} {interval*60} {len(reaches)}']
            if engine=='box-mean':
                lines.append(f"{int(cfg['substeps'])} 0 7 1")
            for reach in reaches:
                if engine=='box-mean':
                    lines.append(f"{reach['downstream']} {len(reach['cells'])}")
                    for j,(dx,bed,n,depth,flow) in enumerate(reach['cells']):
                        spacing=(dx+reach['cells'][j+1][0])/2 if j+1<len(reach['cells']) else 0
                        lines.append(f"{spacing} {bed} {n} {reach['width']} {bed+depth} {flow}")
                    continue
                lines.append(f"{reach['downstream']} {reach['width']} {len(reach['cells'])}")
                for cell in reach['cells']:
                    if len(cell)!=5:raise ValueError('cell layout')
                    lines.append(' '.join(map(str,map(float,cell))))
            for row in [rows[0],*rows]:
                lines.append(' '.join(f"{row['flow_m3s'] if i==source else 0} {float(r['tail_m'])}" for i,r in enumerate(reaches)))
            wave=subprocess.run([args.hydro.with_name('dynamic1d.exe'),engine],input='\n'.join(lines),
                                text=True,capture_output=True,timeout=180,check=True)
            outlet=[r for r in csv.DictReader(io.StringIO(wave.stdout),delimiter='\t')
                    if int(r['reach'])==sinks[0] and int(r['cell'])==len(reaches[sinks[0]]['cells'])-1]
            if len(outlet)!=len(rows):raise ValueError('wave length')
            for r,o in zip(rows,outlet):
                if float(o['end_s'])!=float(r['end_s']):raise ValueError('wave timing')
                r.update(stage_m=o['stage_m'],outlet=o['out_mean_m3s'])
            fields.extend([('stage_m','STAGE','M','INST-VAL'),('outlet','FLOW-OUT','CMS','PER-AVER')])
        if args.couple:
            db,branch,profile=args.couple
            boundary=''.join(r['end_s']+'\t'+r['flow_m3s']+'\n' for r in rows)
            line=subprocess.run([args.hydro,'couple',db,branch,profile],input=boundary,text=True,encoding='utf8',capture_output=True,timeout=180)
            if line.returncode:raise ValueError(line.stderr)
            stages={}
            for s in csv.DictReader(io.StringIO(line.stdout),delimiter='\t'):
                if s['river']+'/'+s['reach']==branch:
                    stages.setdefault(s['profile'],s['stage_m'])
            for r in rows:r['stage_m']=stages[r['end_s']]
            fields.append(('stage_m','STAGE','M','INST-VAL'))
        for field,parameter,unit,kind in fields:
            parts[3]=parameter;parts[6]='M17-CLARK-MUSK' if args.route else 'M16-CN-UH'
            if args.dynamic:parts[6]={'mean':'M18-WAVE','muscl-mean':'M19-MUSCL','box-mean':'M19-BOX'}[engine]
            count=len(rows) if unit!='MM' else len(rain['values'])
            records.append(('/'.join(parts),unit,kind,[float(row[field]) for row in rows[:count]]))
        with lib.Open(str(dest),args.version) as db:
            for path,unit,kind,values in records:
                t=lib.TimeSeriesContainer()
                t.pathname=path;t.startDateTime=' '.join(stamp(a));t.interval=interval
                t.numberValues=len(values);t.units=unit;t.type=kind;t.values=values
                db.put(t)
        report=[]
        with lib.Open(str(dest)) as db:
            if db.version!=args.version:raise ValueError('target version')
            for path,unit,kind,values in records:
                last=a+dt.timedelta(minutes=interval*(len(values)-1))
                r=read(db,path,a,last)
                if len(r['values'])!=len(values) or r['units']!=unit or r['type']!=kind or not all(y is not None and math.isclose(x,y,rel_tol=1e-6,abs_tol=1e-12) for x,y in zip(values,r['values'])):
                    raise ValueError('DSS result mismatch '+path)
                report.append(dict(path=path,count=len(values),end=last.isoformat(),max_abs_error=max(abs(x-y) for x,y in zip(values,r['values']))))
        result=dict(source=rain['version'],version=args.version,records=report,start=a.isoformat(),minutes=interval,
                    cn=float(args.cn),ratio=float(args.ratio),lag_s=float(args.lag),area_km2=float(args.area),
                    rain_mm=sum(rain['values'])*factor,excess_mm=sum(records[1][3]),
                    volume_m3=sum(records[2][3])*interval*60,peak_m3s=max(records[2][3]))
        if args.route:
            result['tc_s']=result.pop('lag_s')
            result['route']=args.route
            result['initial_constant']=args.initial_constant
            result['couple']=args.couple
            result['direct_volume_m3']=sum(records[3][3])*interval*60
        payload=json.dumps(result,allow_nan=False)
        with tempfile.TemporaryDirectory(dir=args.output.parent) as staging:
            local=Path(staging)/'verified.dss'
            shutil.copyfile(dest,local)
            os.link(local,args.output)
        return payload

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('input',type=Path)
    for name in ['path','start','end','cn','ratio','area','lag']:parser.add_argument(name)
    parser.add_argument('version',type=int,choices=[6,7])
    parser.add_argument('output',type=Path)
    parser.add_argument('--hydro',type=Path,default=root/'build/hydro.exe')
    parser.add_argument('--route',nargs=5,metavar=('R_SEC','K_SEC','X','Q0','DAILY_FACTOR'))
    parser.add_argument('--initial-constant',nargs=2)
    parser.add_argument('--dynamic',type=Path)
    parser.add_argument('--couple',nargs=3,metavar=('DB','RIVER/REACH','PROFILE'))
    fd=os.dup(1);os.dup2(2,1)
    payload=run(parser.parse_args())
    with os.fdopen(fd,'w',encoding='utf8') as stream:stream.write(payload)
