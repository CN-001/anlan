import subprocess,sys,io,csv,tempfile,sqlite3,json,math,shutil
from contextlib import closing
from pathlib import Path
exe,h=sys.argv[1:3]
def check(v):
    if not v:raise RuntimeError('M18 mismatch')
def run(mode,data,bad=False):
    p=subprocess.run([exe,mode],input=data,text=True,capture_output=True,timeout=60)
    if bad:check(p.returncode==1 and not p.stdout);return
    if p.returncode:raise RuntimeError(p.stderr)
    return list(csv.DictReader(io.StringIO(p.stdout),delimiter='\t'))
def near(x,y):check(math.isclose(float(x),y,abs_tol=1e-8))
lake='1 300 1 -1 8 3 10 0 .03 2 0 10 1 .03 1 0 10 .5 .03 1.5 0 0 2 0 2'
for row in run('wave',lake):near(row['stage_m'],2);near(row['Q_m3s'],0)
run('wave',lake.replace('-1','0'),True)
run('wave',lake+' 9',True)
cell=' 100 0 0 1 '
geo='2 60 3 '+''.join(f'{d} 5 2'+(cell+str(q))*2+' ' for d,q in [(2,1),(2,2),(-1,3)])
bc='1 0 2 0 0 1 '
a=run('wave',geo+bc*3)
for r in a:near(r['balance_m3'],0);near(r['Q_m3s'],[1,2,3][int(r['reach'])])
a=run('mean',geo+bc+'2 0 2 0 0 1 '+bc)
check(float(a[-1]['out_mean_m3s'])>3)
for r in a:near(r['balance_m3'],0)
pool='2 20 3 0 0 0 1 100 1 2 300 3 100 1 3 1'
s=q=1
for r,i in zip(run('pool',pool),[3,1]):
    s=(100*s+10*(i+q-s))/110
    near(r['flow_m3s'],s);near(r['storage_m3'],100*s);near(r['stage_m'],1+(s-1)/2);q=i
run('pool',pool.replace('100 1 3','100 1 500'),True)
run('pool',pool.replace('300','90'),True)
c='3 450 1000 20 1 .001 .02 3 3 5 3'
v=(20/22)**(2/3)*.001**.5/.02
speed=v*(1+40/66)
k=1000/speed;x=.5*(1-v/speed)
p=3.;o=3.
for r,i in zip(run('cunge',c),[3,5,3]):
    u=float(r['flow_m3s'])
    near(r['K_s'],k);near(r['X'],x)
    near(k*(x*(i-p)+(1-x)*(u-o)),225*(i+p-o-u));p=i;o=u
run('cunge',c.replace('450','1'),True)
with tempfile.TemporaryDirectory() as t:
    root=Path(t)
    for name,src in [('hms','fixtures/HMS/H-001/raw'),('gis','fixtures/GIS/world/raw')]:
        if name=='gis':
            src=shutil.copytree(src,root/'copy')
            with next(src.rglob('*.[sS][hH][pP]')).open('r+b') as f:f.seek(100);f.write(bytes(4))
        subprocess.run([h,'import',src,root/name],check=True)
        with closing(sqlite3.connect(root/name)) as db:
            if name=='gis':check(db.execute('select index_status from layer_alignment').fetchone()==('sequence',))
            else:check(db.execute("select value from metadata where id='tifton.basin' and key='basin.groundwater 2 routing coefficient'").fetchone()==('500',))
    proj=root/'unsteady';proj.mkdir()
    (proj/'small.u01').write_text('Flow Title=Pulse\nBoundary Location=A,B,1\nInterval=1HOUR\nFlow Hydrograph= 2\n 1 2\n')
    (proj/'small.p01').write_text('Plan Title=Test\nFlow File=u01\nComputation Interval=30SEC\n')
    (proj/'reach.basin').write_text('Reach: Test\n Route: Modified Puls\n Number of Reaches: 4\nEnd:\n')
    subprocess.run([h,'import',proj,root/'mixed'],check=True)
    with closing(sqlite3.connect(root/'mixed')) as db:
        m=dict(db.execute('select key,value from metadata'))
        check(m['basin.route']=='Modified Puls' and m['unsteady.interval']=='1HOUR' and m['computation interval']=='30SEC')
        check(db.execute("select status from links where dst='small.u01'").fetchone()==('ok',))
    for ver in (6,7):
        args=[sys.executable,'tools/runoff_dss.py','fixtures/DSS/sample7/raw/sample7.dss','/GREEN RIVER/GLENFIR/PRECIP-INC//1Hour/OBS/','1992-04-22T01:00','1992-04-26T00:00','85','.2','10','10800',str(ver),root/f'{ver}.dss','--route','7200','3600','.2','2','.98','--dynamic','examples/M18/network.json','--hydro',h]
        report=json.loads(subprocess.check_output(args))
        check(len(report['records'])==8 and report['version']==ver)
print('M18 PASS')
