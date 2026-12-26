import csv,io,sys,subprocess,tempfile,json,math,sqlite3
from pathlib import Path
from contextlib import closing
h,d=sys.argv[1:3]
def run(*args,data=None,fail=False):
    p=subprocess.run(args,input=data,text=True,encoding='utf8',capture_output=True,timeout=90)
    if p.returncode!=int(fail) or (fail and p.stdout):raise RuntimeError((args,p.stderr[-500:]))
    return p.stdout
def rows(t):return list(csv.DictReader(io.StringIO(t),delimiter='\t'))
def near(x,y,tol=1e-8):
    if not math.isclose(float(x),float(y),rel_tol=tol,abs_tol=tol):raise RuntimeError((x,y))
def check(v):
    if not v:raise RuntimeError('M17 mismatch')
sample=Path('fixtures/DSS/sample7/raw/sample7.dss')
path='/GREEN RIVER/GLENFIR/PRECIP-INC//1Hour/OBS/'
window=['1992-04-22T01:00','1992-04-26T00:00']
rain=''.join(str(float(x.split()[1])*25.4)+'\n' for x in run(d,'read',sample,path,*window).splitlines()[1:])
args=[h,'event','3600','85','.2','10','10800','7200','3600','.2','2','.98']
event=run(*args,data=rain)
r=rows(event)
check(len(r)==162)
last=prev=2
for i,v in enumerate(r):
    q=float(v['flow_m3s']);u=float(v['inflow_m3s'])
    near(v['base_m3s'],2*.98**((i+1)/24))
    near(u,float(v['base_m3s'])+float(v['direct_m3s']))
    near((u+prev-q-last)/2,.2*(u-prev)+.8*(q-last))
    prev,last=u,q
near(sum(float(v['direct_m3s'])*3600 for v in r),17684.504390914)
pulse=rows(run(*args,'2','1',data='5\n4\n0\n'))
near(pulse[0]['excess_mm'],2);near(pulse[1]['excess_mm'],3)
near(sum(float(x['direct_m3s'])*3600 for x in pulse),50000)
near(pulse[0]['direct_m3s'],2*10000/3600*math.sqrt(2)*(1/3)**1.5*.2)
run(*args[:8],'72000',*args[9:],data=rain,fail=True)
with tempfile.TemporaryDirectory() as t:
    root=Path(t)
    for name,folder in [('ras','RAS/EX1'),('gis','GIS/world'),('hms','HMS/H-001')]:
        run(h,'import','fixtures/'+folder+'/raw',root/name)
    with closing(sqlite3.connect(root/'gis')) as db:
        check(db.execute('select records,status from layer_alignment').fetchone()==(246,'ok'))
        db.execute("update metadata set value='245' where key='dbf_records'")
        check(db.execute('select status from layer_alignment').fetchone()==('count_mismatch',))
    with closing(sqlite3.connect(root/'hms')) as db:
        m=dict(db.execute("select key,value from metadata where id='tifton.basin'"))
        check(m['basin.baseflow']=='SMA Groundwater' and float(m['basin.gw-2 initial baseflow'])==20)
    branch='Butte Cr./Tributary'
    boundary=''.join(x['end_s']+'\t'+x['flow_m3s']+'\n' for x in r)
    line=run(h,'couple',root/'ras',branch,'1',data=boundary)
    s=rows(line);check(len(s)==10*len(r))
    for i,x in enumerate(r):
        group={v['station']:v for v in s[i*10:i*10+10]}
        q=float(x['flow_m3s'])
        near(group['0.2']['Q_m3s'],q)
        near(group['10']['Q_m3s'],500*.028316846592)
        near(group['9.79']['Q_m3s'],q+500*.028316846592)
        near(group['9.5']['Q_m3s'],q+550*.028316846592)
        check(all(abs(float(y['residual_m']))<=1e-8 and y['profile']==x['end_s'] for y in group.values()))
    run(h,'couple',root/'ras',branch,'1',data='1\t2\n1\t2\n',fail=True)
    plan=root/'rain.tsv'
    plan.write_text('\t'.join(['regular',str(sample.resolve()),path,*window]),'utf8')
    run(sys.executable,'tools/dss_convert.py',plan,'6',root/'input.dss')
    for version,source in [(6,sample),(7,root/'input.dss')]:
        report=json.loads(run(sys.executable,'tools/runoff_dss.py',source,path,*window,'85','.2','10','10800',str(version),root/f'{version}.dss','--route',*args[7:],'--couple',root/'ras',branch,'1','--hydro',h))
        check(report['source']==13-version and len(report['records'])==7)
        near(report['direct_volume_m3'],17684.504390914)
        if version==7:
            rec=report['records'][-1]
            stages=run(d,'read',root/'7.dss',rec['path'],window[0],rec['end'][:16]).splitlines()[1:]
            check(len(stages)==len(r))
            for a,b in zip(stages,s[::10]):near(a.split()[1],b['stage_m'],1e-6)
    if len(sys.argv)==4:
        folder=Path(sys.argv[3]);folder.mkdir()
        for name,txt in [('event',event),('surface',line.replace('profile','end_s',1))]:
            (folder/(name+'.tsv')).write_text(txt,'utf-8-sig')
        for v in ('6','7'):(folder/(v+'.dss')).write_bytes((root/(v+'.dss')).read_bytes())
    print('M17',len(s),max(abs(float(x['residual_m'])) for x in s))

