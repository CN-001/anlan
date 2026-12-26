"""Independent segment clipping on EX1 plus exchange and resampling regression."""
from pathlib import Path
from contextlib import closing
import csv,io,math,json,sqlite3,sys,subprocess,tempfile,hashlib
hydro,dss=sys.argv[1:3]
def check(ok,detail):
    if not ok:raise RuntimeError(detail)
def close(x,y,tol=2e-9):
    check(math.isclose(float(x),y,rel_tol=tol,abs_tol=tol),(x,y))
def run(*args,fail=False):
    p=subprocess.run(args,capture_output=True,timeout=45)
    check(p.returncode==(1 if fail else 0),(args,p.returncode,p.stderr[-1000:]))
    return p.stdout.decode('utf8')
def rows(text):
    return list(csv.DictReader(io.StringIO(text),delimiter='\t'))
def hydraulic(points,rough,h):
    # EX1 roughness changes coincide with vertices. Split the original polyline
    # at those vertices and integrate wetted segments without the C++ level table.
    area=[0.]*3
    perimeter=[0.]*3
    width=0
    for (x,z),(u,v) in zip(points,points[1:]):
        j=max(i for i,(start,_) in enumerate(rough) if start<=x)
        if min(z,v)>=h:continue
        if max(z,v)>h:
            xi=x+(h-z)*(u-x)/(v-z)
            if z>h:x,z=xi,h
            else:u,v=xi,h
        area[j]+=(u-x)*(h-(z+v)/2)
        width+=u-x
        perimeter[j]+=math.hypot(u-x,v-z)
    k=[a*(a/p)**(2/3)/n if p else 0 for a,p,(_,n) in zip(area,perimeter,rough)]
    return sum(area),sum(perimeter),width,k

def verify_state(row,groups):
    pts,rough=groups[row['byte_end']]
    h=float(row['stage_m'])
    a,p,w,k=hydraulic(pts,rough,h)
    for field,v in zip(['area_m2','perimeter_m','width_m','K_left','K_channel','K_right','K'],[a,p,w,*k,sum(k)]):
        close(row[field],v)
    close(row['radius_m'],a/p if p else 0)
    close(row['depth_m'],h-min(z for x,z in pts))
    q=sum(k)*math.sqrt(.001)
    qc=math.sqrt(9.80665*a**3/w) if w else 0
    close(row['Q_m3s'],q);close(row['Qc_m3s'],qc)
    return q,qc

def import_db(name,src):
    db=root/(name+'.db')
    run(hydro,'import',src,db)
    return closing(sqlite3.connect(db))

with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    with import_db('ex','fixtures/RAS/EX1/raw') as con:
        db=root/'ex.db'
        groups={}
        for k, in con.execute('select distinct byte_end from sections'):
            def values(sql):
                return list(con.execute(sql,(k,)))
            points=values('select distance,elevation from sections where byte_end=? order by point')
            ns=values('select distance,manning from roughness where section_end=? order by segment')
            groups[str(k)]=([(x*.3048,z*.3048) for x,z in points],[(x*.3048,n) for x,n in ns])
        table=run(hydro,'table',db,'FT','.001','4')
        states=rows(table)
        check(len(groups)==10 and len(states)==250,'table coverage')
        for s in states:verify_state(s,groups)
        results=[]
        for r,t,station,profile,cfs in con.execute('select river,reach,station,profile,discharge from flows order by byte_end,discharge'):
            flow=cfs*.028316846592
            output=rows(run(hydro,'depth',db,'FT','.001',str(flow)))
            match=[x for x in output if (x['river'],x['reach'],x['station'])==(r,t,station)]
            check([x['kind'] for x in match]==['normal','critical'],match)
            for i,x in enumerate(match):
                q=verify_state(x,groups)[i]
                close(q,flow)
                check(abs(float(x['residual_m3s']))<=1e-10*flow and 0<=int(x['iterations'])<=100,x)
                results.append(dict(profile=profile,input_cfs=cfs,test_slope=.001,**x))
        check(len(results)==24,'profile coverage')
        check(all(r['kind'].endswith('_no_root') for r in rows(run(hydro,'depth',db,'FT','.001','1e10'))),'unbounded depth')
        for arg in [('depth','0','10'),('depth','.001','-1'),('table','.001','0')]:
            run(hydro,arg[0],db,'FT',*arg[1:],fail=True)
    with import_db('hms','fixtures/HMS/H-001/raw') as db:
        meta=dict(db.execute("select key,value from metadata where key like 'gage.%'"))
        def fields(k):return sorted(v for name,v in meta.items() if name.endswith('.'+k))
        check(fields('expected_points')==['3065']*2 and fields('step_seconds')==['900']*2,meta)
        check(fields('query_path')==['/ARS/000038/PRECIP-CUM//15MIN/OBS/','/ARS/74006/FLOW//15MIN/OBS/'],meta)
    with import_db('world','fixtures/GIS/world/raw') as db:
        meta=dict(db.execute("select key,value from metadata where key like 'dbf%'"))
        check(meta['dbf_layout']=='ok' and [meta[f'dbf.field.{i}.name'] for i in range(11)]==
              'FIPS ISO2 ISO3 UN NAME AREA POP2005 REGION SUBREGION LON LAT'.split(),'world fields')
    plan=Path('examples/M15/events.tsv')
    items=[s.split('\t') for s in plan.read_text('utf-8-sig').splitlines()]
    source=plan.parent/items[3][1]
    digest=lambda:hashlib.sha256(source.read_bytes()).hexdigest()
    before=digest()
    six=root/'six.dss';seven=root/'seven.dss'
    for version,dest in [(6,six),(7,seven)]:
        info=json.loads(run(sys.executable,'tools/dss_convert.py',plan,str(version),dest))
        event=info['records'][3]
        check(len(info['records'])==4 and event['source']==13-version and event['events']==10 and event['max_abs_error']==0,info)
        plan=root/'back.tsv'
        plan.write_text('\n'.join('\t'.join([k,six.name,*fields]) for k,_,*fields in items),'utf8')
    check(digest()==before,'event source changed')
    check(run(dss,'events',source,*items[3][2:])==run(dss,'events',seven,*items[3][2:]),'time and value')
    def sample(i,unit,step):
        return run(dss,'resample',seven,*items[i][2:],unit,str(step)).splitlines()
    mean=sample(0,'CFS',7200)
    check(mean[0].startswith('kind\tPER-AVER') and mean[2:]==['7200000000\t2397.75','14400000000\t2369.25'],mean)
    fine=sample(0,'CFS',1800)
    check(len(fine)==11 and fine[3]=='1800000000\t2405.5',fine)
    rain=sample(1,'mm',172800)
    check(rain[0].startswith('kind\tPER-CUM') and len(rain)==4,rain)
    close(sum(float(x.split()[1]) for x in rain[2:]),sum([.5400000214576721,.009999999776482582,.7599999904632568,.25])*25.4)
    for i,unit,dt in [(1,'mm',3600),(0,'CFS',10800),(3,'CFS',60)]:
        run(dss,'resample',seven,*items[i][2:],unit,str(dt),fail=True)
    if len(sys.argv)==4:
        folder=Path(sys.argv[3])
        folder.mkdir()
        with (folder/'EX1-table.tsv').open('x',encoding='utf-8-sig',newline='') as f:f.write(table)
        with (folder/'EX1-depth.tsv').open('x',encoding='utf-8-sig',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=results[0],delimiter='\t')
            writer.writeheader();writer.writerows(results)
    print('EX1',len(states),'states',len(results),'roots, max absolute residual',max(abs(float(r['residual_m3s'])) for r in results))

