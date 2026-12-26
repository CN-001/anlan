"""M1.6 independent balances. Optional last argument creates a fresh evidence directory."""
import csv,io,hashlib,math,json,sqlite3,tempfile,subprocess,sys
from pathlib import Path
from contextlib import closing
hydro,dss=sys.argv[1:3]
def check(ok,msg):
    if not ok:raise RuntimeError(msg)
def near(a,b,tol=1e-8):
    check(math.isclose(float(a),float(b),rel_tol=tol,abs_tol=tol),(a,b))
def run(*args,data=None,fail=False):
    p=subprocess.run(args,input=data,capture_output=True,text=True,encoding='utf8',timeout=60)
    check(p.returncode==(1 if fail else 0),(args,p.returncode,p.stderr[-500:]))
    if fail:check(not p.stdout,'partial results')
    return p.stdout
def rows(s):
    return list(csv.DictReader(io.StringIO(s),delimiter='\t'))
ex=Path('fixtures/RAS/EX1/raw')
sample=Path('fixtures/DSS/sample7/raw/sample7.dss')
rainpath='/GREEN RIVER/GLENFIR/PRECIP-INC//1Hour/OBS/'
window=['1992-04-22T01:00','1992-04-26T00:00']
def hashes():
    return {str(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in [sample,*ex.glob('*')]}
before=hashes()
def geometry(pts,ns,z):
    # EX1 changes n only at survey vertices.
    A=[0.]*3;P=[0.]*3
    for (x,y),(u,v) in zip(pts,pts[1:]):
        part=max(i for i,(a,_) in enumerate(ns) if a<=x)
        if min(y,v)>=z:continue
        if max(y,v)>z:
            cross=x+(z-y)*(u-x)/(v-y)
            if y>z:x,y=cross,z
            else:u,v=cross,z
        A[part]+=(u-x)*(z-(y+v)/2)
        P[part]+=math.hypot(u-x,y-v)
    K=[a*(a/p)**(2/3)/n if p else 0 for a,p,(_,n) in zip(A,P,ns)]
    return A,K
def hydraulics(db):
    table=run(hydro,'steady',db)
    check(table==run(hydro,'steady',db,'normal','0.0004'),'source slope')
    for args in [('stage','25'),('critical',)]:
        overrides=rows(run(hydro,'steady',db,*args))
        check(len(overrides)==30,'boundary coverage')
        for r in overrides:
            if r['station']=='9.5':
                if args[0]=='stage':near(r['stage_m'],25)
                else:near(r['Fr'],1)
    for args in [('stage','23'),('normal','0')]:run(hydro,'steady',db,*args,fail=True)
    line=rows(table)
    check(len(line)==30,'profile count')
    with closing(sqlite3.connect(db)) as con:
        geo={}
        for k,station in con.execute('select byte_end,station from sections where point=0'):
            pts=[(x*.3048,y*.3048) for x,y in con.execute('select distance,elevation from sections where byte_end=? order by point',(k,))]
            ns=[(x*.3048,n) for x,n in con.execute('select distance,manning from roughness where section_end=? order by segment',(k,))]
            geo[station]=pts,ns
        network={'0.2':'0.1','0.1':'0.0','0.0':'9.79','10':'9.9','9.9':'9.8','9.8':'9.79','9.79':'9.7','9.7':'9.6','9.6':'9.5'}
        results=[]
        for name,flow in [('10 yr',[100,500,600,650]),('50 yr',[500,2000,2500,2700]),('100 yr',[1500,5000,6500,7000])]:
            state={}
            for r in line:
                if r['profile']!=name:continue
                station=r['station']
                q,z=float(r['Q_m3s']),float(r['stage_m'])
                near(q,flow[0 if station.startswith('0.') else 1 if station in ('10','9.9','9.8') else 2 if station in ('9.79','9.7') else 3]*.028316846592)
                A,K=geometry(*geo[station],z)
                flows=[q*k/sum(K) for k in K]
                vh=sum(f**3/a**2 for a,f in zip(A,flows) if a)/(2*9.80665*q)
                near(r['energy_m'],z+vh);near(r['Sf'],(q/sum(K))**2)
                check(0<float(r['Fr'])<1,'regime')
                state[station]=(q,z,vh,sum(K),flows,r)
            check(len(state)==10,name)
            near(state['9.5'][-1]['Sf'],.0004,1e-11)
            near(state['0.0'][0]+state['9.8'][0],state['9.79'][0])
            for key,dst in network.items():
                q,z,vh,k,fs,r=state[key]
                q2,z2,vh2,k2,fs2,_=state[dst]
                lengths=[450,500,550] if key in ('10','9.9') else [{'0.0':60,'9.8':50}.get(key,500)]*3
                length=.3048*sum(l*(u+v) for l,u,v in zip(lengths,fs,fs2))/(q+q2)
                hf=length*((q+q2)/(k+k2))**2
                hl=abs(vh-vh2)*(.3 if vh>vh2 else .1)
                near(r['length_m'],length);near(r['friction_m'],hf);near(r['local_m'],hl)
                err=z+vh-z2-vh2-hf-hl
                near(err,0,1.01e-8);results.append(abs(err))
        for sql in ["update flows set discharge=1 where station='0.2'",
                    "delete from metadata where key='ras.dn slope'",
                    "update metadata set value='Fall River,Upper Reach' where key='ras.dn river,reach'",
                    "update links set status='missing' where src='ex1.p01'",
                    "update metadata set value='supercritical flow' where key='flow_regime'"]:
            bad=db.with_name('bad.db')
            with closing(sqlite3.connect(bad)) as clone:
                con.backup(clone)
                clone.execute(sql);clone.commit()
            run(hydro,'steady',bad,fail=True)
    return table,max(results)

def storm():
    raw=run(dss,'read',sample,rainpath,*window).splitlines()
    check('INCHES' in raw[0] and 'PER-CUM' in raw[0],raw[0])
    rain=[float(s.split()[1])*25.4 for s in raw[1:]]
    text=run(hydro,'runoff','3600','85','0.2','10','5400',data=''.join(str(x)+'\n' for x in rain))
    data=rows(text)
    check(len(rain)==96 and len(data)==101,'storm length')
    S=25400/85-254
    def excess(p):
        return (p-.2*S)**2/(p+.8*S) if p>.2*S else 0
    def triangle(t):
        return max(0,min(t/2,(16/3-t)/(10/3)))*2/(16/3)
    # Integrate each straight limb by trapezoids, including the fractional last bin.
    kernel=[(triangle(i)+triangle(i+1))/2*min(1,16/3-i) for i in range(6)]
    near(sum(kernel),1)
    for i,r in enumerate(data):
        wet=excess(sum(rain[:i+1]))-excess(sum(rain[:i]))
        near(r['excess_mm'],wet)
        near(float(r['loss_mm'])+wet,rain[i] if i<96 else 0)
        q=sum(kernel[j]*float(data[i-j]['excess_mm']) for j in range(min(i+1,6)))*10000/3600
        near(r['flow_m3s'],q)
    volume=sum(float(r['flow_m3s'])*3600 for r in data)
    near(volume,excess(sum(rain))*10000)
    for bad in ['-1\n','NaN\n','']:
        run(hydro,'runoff','3600','85','0.2','10','5400',data=bad,fail=True)
    return text,volume

with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    db=root/'ex.db'
    run(hydro,'import',ex,db)
    line,err=hydraulics(db)
    storm_data,vol=storm()
    hms=root/'hms.db'
    run(hydro,'import','fixtures/HMS/H-001/raw',hms)
    with closing(sqlite3.connect(hms)) as con:
        fields=dict(con.execute("select key,value from metadata where id='tifton.basin' or id='1970.control'"))
        check(fields['basin.transform']=='Clark' and fields['basin.lossrate']=='Soil Moisture Account' and fields['control.time interval']=='60',fields)
    world=Path('fixtures/GIS/world/raw')
    gis=root/'world.db'
    run(hydro,'import',world,gis)
    dbf=next(world.glob('*.dbf'))
    attr=run(hydro,'attributes',gis,dbf.name,'cp1252')
    rec=rows(attr);check(len(rec)==246,'GIS records')
    b=dbf.read_bytes();offset=int.from_bytes(b[8:10],'little');stride=int.from_bytes(b[10:12],'little')
    for i,r in enumerate(rec):
        pos=offset+i*stride
        check(int(r['record'])==i+1 and r['NAME']==b[pos+11:pos+61].decode('cp1252').strip(),i)
    six=root/'rain6.dss';plan=root/'plan.tsv'
    plan.write_text('\t'.join(['regular',str(sample.resolve()),rainpath,*window]),'utf8')
    run(sys.executable,'tools/dss_convert.py',plan,'6',six)
    reports=[]
    for version,src in [(6,sample),(7,six)]:
        dest=root/f'event{version}.dss'
        args=[sys.executable,'tools/runoff_dss.py',src,rainpath,*window,'85','0.2','10','5400',str(version),dest,'--hydro',hydro]
        report=json.loads(run(*args))
        check(report['source']==13-version and report['version']==version,'DSS version')
        near(report['volume_m3'],vol);reports.append(report)
        check([r['count'] for r in report['records']]==[96,96,101],report)
        original=dest.read_bytes();run(*args,fail=True);check(dest.read_bytes()==original,'overwrite')
        if version==7:
            r=report['records'][2]
            actual=run(dss,'volume',dest,r['path'],window[0],r['end'][:16])
            near(actual.split()[0],vol,1e-6)
    check(before==hashes(),'source hashes')
    summary=dict(max_energy_error_m=err,profiles=3,sections=30,steps=27,volume_m3=vol,exchange=reports)
    if len(sys.argv)==4:
        output=Path(sys.argv[3]);output.mkdir()
        for name,content in [('EX1-steady.tsv',line),('GreenRiver-runoff.tsv',storm_data),('world.tsv',attr)]:
            (output/name).write_text(content,'utf-8-sig')
        (output/'summary.json').write_text(json.dumps(summary,indent=2),'utf8')
    print('M16 verified',err,vol)

