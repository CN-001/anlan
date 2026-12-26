import csv,io,json,math,sqlite3,subprocess,sys,tempfile
from contextlib import closing
from pathlib import Path
exe,hydro=sys.argv[1:3]
def check(ok,msg):
    if not ok:raise RuntimeError(msg)
def solve(mode,data,bad=False):
    p=subprocess.run([exe,mode],input=data,text=True,capture_output=True,timeout=60)
    if bad:
        check(p.returncode==1 and not p.stdout,'unsafe failure')
        return
    check(not p.returncode,p.stderr)
    rows=list(csv.DictReader(io.StringIO(p.stdout),delimiter='\t'))
    check(rows and max(abs(float(r['balance_m3'])) for r in rows)<1e-6,'volume')
    return rows
def near(x,y,tol=1e-7):
    check(abs(float(x)-float(y))<=tol,(x,y))
demo=Path('examples/M19/demo.in').read_text()
a=solve('box',demo)
check(len(a)==1200,'demo rows')
for j in range(0,len(a),10):
    group=a[j:j+10]
    near(group[2]['stage_m'],group[6]['stage_m'])
    near(group[5]['stage_m'],group[6]['stage_m'])
    near(float(group[2]['Q_m3s'])+float(group[5]['Q_m3s']),group[6]['Q_m3s'])
# Rising downstream stage must propagate to both upstream branches.
back='10 60 3 6 0 7 1\n'+'\n'.join(demo.splitlines()[1:14])+'\n'
back+='\n'.join(f'0 0 0 0 0 {1+.01*j}' for j in range(11))
r=solve('box',back)
check(all(float(r[j]['stage_m'])>1 for j in [-10,-7]),'no backwater')
check(any(float(row['Q_m3s'])<0 for row in r),'no reversal')
solve('box',demo.replace('2 3\n','0 3\n',1),True)
solve('box',demo.replace('10 0 14 4','1 0 14 4',1),True)
solve('box',demo.replace('6 0 7 1','6 0 7 0',1),True)
# Trapezoid bottom width 6 m, side slopes 1:1, depth 1 m.
line='1 10 1 1 0 7 1 -1 2 '
shape=' 0 .02 0 1 0 4 0 4 4 0 10 0 14 4 '
near(solve('box',line+'100'+shape+'0'+shape+'0 1 0 1')[0]['storage_m3'],700)
lake='1 30 1 -1 5 3 10 0 .02 2 0 10 1 .02 1 0 10 2 .02 0 0 0 2 0 2'
for row in solve('muscl',lake):near(row['stage_m'],2);near(row['Q_m3s'],0)
dry='10 1 1 -1 5 5 '+'10 0 .02 0 0 '*5+'1 0 '*11
wet=solve('muscl',dry)
check(all(float(r['stage_m'])>=0 for r in wet) and float(wet[-4]['stage_m'])>0,'wet front')
near(wet[-1]['storage_m3'],10)
solve('muscl',dry.replace('10 0 .02 0 0','10 0 .02 0 3',1),True)
with tempfile.TemporaryDirectory() as t:
    root=Path(t)
    proj=root/'ras';proj.mkdir()
    (proj/'a.p01').write_text('Plan Title=Mixed\nUNET Froude Reduction=True\nUNET Froude Limit= 1.6\nUNET Froude Power= 7\n')
    subprocess.run([hydro,'import',proj,root/'ras.db'],check=True)
    with closing(sqlite3.connect(root/'ras.db')) as db:
        d=dict(db.execute('select key,value from metadata'))
        near(d['unet froude limit'],1.6);near(d['unet froude power'],7)
    for ver in (6,7):
        cmd=[sys.executable,'tools/runoff_dss.py','fixtures/DSS/sample7/raw/sample7.dss','/GREEN RIVER/GLENFIR/PRECIP-INC//1Hour/OBS/','1992-04-22T01:00','1992-04-26T00:00','85','.2','10','10800',str(ver),root/f'{ver}.dss','--route','7200','3600','.2','2','.98','--dynamic','examples/M19/network.json','--hydro',hydro]
        obj=json.loads(subprocess.check_output(cmd))
        check(len(obj['records'])==8 and obj['version']==ver,'DSS')
        check(all(r['path'].endswith('/M19-BOX/') and r['count'] in (96,162) for r in obj['records']),'DSS series')
sys.path.insert(0,'desktop')
from ex1 import scenario
ex=solve('box',scenario(Path('fixtures/RAS/EX1/raw/EX1.g01')))
check(len(ex)==1200 and float(ex[600]['stage_m'])>23.2,'EX1 dynamic')
for n in (50,100,200):
    dx=100/n
    c=math.sqrt(9.80665)
    def depth(x):return 1+1e-5*math.exp(-((x-30)/6)**2)
    profile=[depth((i+.5)*dx) for i in range(n)]
    data=f'100 .05 1 -1 1 {n} '+' '.join(f'{dx} 0 0 {h} {c*(h-1)}' for h in profile)+' '+'0 1 '*101
    def error(mode):
        rows=solve(mode,data)[-n:]
        return sum(abs(float(r['stage_m'])-depth((i+.5)*dx-5*c)) for i,r in enumerate(rows))/n
    low,high=error('wave'),error('muscl')
    print('smooth pulse',n,low,high)
    check(high<.5*low,'smooth pulse')
def constant(cn,ratio):
    cmd=[hydro,'event','3600',cn,ratio,'10','10800','7200','3600','.2','2','.98','0','0']
    return subprocess.check_output(cmd,input='10\n',text=True)
check(constant('0','2')==constant('85','.2'),'unused CN and Ia/S placeholders')
print('M19 PASS')
