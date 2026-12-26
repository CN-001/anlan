"""M1.4 real models and analytic invariants. All writes use temporary directories."""
import csv,hashlib,io,json,math,sqlite3,subprocess,sys,tempfile
from contextlib import closing
from pathlib import Path
hydro,dss=sys.argv[1:]
def check(v,context):
    if not v:raise RuntimeError(context)
def run(*args,fail=False):
    p=subprocess.run(args,capture_output=True,timeout=40)
    check(p.returncode==(1 if fail else 0),(args,p.returncode,p.stderr[-1000:]))
    return p.stdout.decode('utf8')
def close(x,y):
    check(math.isclose(float(x),y,rel_tol=1e-11,abs_tol=1e-11),(x,y))
for x,u,v,y in [(32,'F','C',0),(212,'Fahrenheit','DEGC',100),(1,'IN','mm',25.4),
                  (1,'CFS','CMS',.028316846592),(1,'AC-FT','M3',1233.48183754752),
                  (1,'in/hr','mm/hr',25.4),(24,'hour','day',1)]:
    close(run(hydro,'convert',str(x),u,v),y)
for u,v in [('ft','m2'),('IN','CMS'),('unknown','CFS')]:
    run(hydro,'convert','1',u,v,fail=True)

def reference(points,h):
    # Integrate the positive depth using independently derived zero crossings.
    area=[];length=[];width=[]
    for (x,z),(u,v) in zip(points,points[1:]):
        knots=[(x,z),(u,v)]
        if min(z,v)<h<max(z,v):
            knots.insert(1,((x*(v-h)+u*(h-z))/(v-z),h))
        for a,b in zip(knots,knots[1:]):
            if min(a[1],b[1])>=h:continue
            width.append(b[0]-a[0])
            length.append(math.dist(a,b))
            area.append((b[0]-a[0])*(h-(a[1]+b[1])/2))
    A,P,W=map(math.fsum,(area,length,width))
    return A*.3048**2,P*.3048,W*.3048,(A/P if P else 0)*.3048

with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    def model(name,folder):
        file=root/(name+'.db')
        run(hydro,'import',folder,file)
        return closing(sqlite3.connect(file))
    with model('ras','fixtures/RAS/EX1/raw') as db:
        groups={}
        for key,x,z in db.execute('select byte_end,distance,elevation from sections order by byte_end,point'):
            groups.setdefault(str(key),[]).append((x,z))
        check(len(groups)==10,'sections')
        for h in [60,70,75,80,82.5,90,120]:
            table=run(hydro,'section',root/'ras.db',str(h),'ft')
            results=list(csv.DictReader(io.StringIO(table),delimiter='\t'))
            check({r['byte_end'] for r in results}==set(groups),'keys')
            for r in results:
                pts=groups[r['byte_end']]
                for col,y in zip(('area_m2','perimeter_m','width_m','radius_m'),reference(pts,h)):close(r[col],y)
                check((int(r['open_left']),int(r['open_right']))==(pts[0][1]<h,pts[-1][1]<h),'endpoints')
        run(hydro,'section',root/'ras.db','80','CMS',fail=True)
        run(hydro,'section',root/'ras.db','80','m',fail=True)
    with model('hms','fixtures/HMS/H-001/raw') as db:
        fields=dict(db.execute("select key,value from metadata where key like 'gage.%'"))
        for suffix,values in [('duration_seconds',['2757600']*2),('unit',['CFS','IN']),('start_local_seconds',['12877200']*2)]:
            check(sorted(v for k,v in fields.items() if k.endswith('.'+suffix))==values,fields)
    with model('world','fixtures/GIS/world/raw') as db:
        m=dict(db.execute('select key,value from metadata'))
        check(m['invalid_rings']=='0' and m['vertices']=='26264',m)
        for axis,v in zip(('xmin','ymin','xmax','ymax'),(-180,-90,180.00000190734863,83.570268630981445)):
            close(m['actual_'+axis],v)
    plan=Path('examples/M14/gaps.tsv')
    src=Path('fixtures/DSS/sample7/raw/sample7.dss')
    sha=lambda:hashlib.sha256(src.read_bytes()).hexdigest()
    before=sha()
    rows=[s.split('\t') for s in plan.read_text('utf-8-sig').splitlines()]
    six=root/'流量6.dss';seven=root/'流量7.dss'
    for version,dest in [(6,six),(7,seven)]:
        report=json.loads(run(sys.executable,'tools/dss_convert.py',plan,str(version),dest))
        a,b,c=report['records']
        check(a['missing']==1 and b['missing']==0 and c['points']==34 and c['curves']==1,report)
        check(all(r['source']==13-version and r['max_abs_error']==0 for r in (a,b,c)),report)
        plan=root/'back.tsv'
        plan.write_text('\n'.join('\t'.join([k,six.name,*parts]) for k,_,*parts in rows),'utf8')
    check(sha()==before,'input changed')
    check(run(dss,'paired',src,rows[2][2])==run(dss,'paired',seven,rows[2][2]),'curve')
    flow=run(dss,'series',seven,*rows[0][2:],'CMS').splitlines()
    check(flow[1]=='0\tNA' and len(flow)==7,flow)
    close(flow[2].split()[1],2411*.028316846592)
    rain=run(dss,'series',seven,*rows[1][2:],'mm').splitlines()
    close(rain[1].split()[1],.5400000214576721*25.4)
    run(dss,'volume',seven,*rows[1][2:],fail=True)
    run(dss,'volume',seven,*rows[0][2:],fail=True)
    event=Path('examples/M13/mixed.tsv').read_text('utf-8-sig').splitlines()[3].split('\t')
    peaks=run(dss,'series',Path('examples/M13')/event[1],*event[2:],'CMS').splitlines()[1:]
    check(len(peaks)==10,'events')
    close(max(float(s.split()[1]) for s in peaks),117000*.028316846592)
print('M1.4 verified 70 sections, HMS, GIS, units, events, DSS7/6/7')

