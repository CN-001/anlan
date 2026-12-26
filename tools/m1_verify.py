"""M1 integration checks. All writes go into fresh temporary directories."""
from pathlib import Path
import datetime as dt
import hashlib, json, math, sqlite3, subprocess, sys, tempfile
from dss_bridge import run as legacy

native,worker=map(Path,sys.argv[1:])
sample=Path('fixtures/DSS/sample7/raw/sample7.dss')
hms=Path('fixtures/HMS/H-001/raw')
six=hms/'Tifton_Group12.dss'
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def check(ok,msg):
    if not ok:raise AssertionError(msg)
def call(*args,fail=False):
    p=subprocess.run(list(map(str,args)),capture_output=True,timeout=45)
    check((p.returncode==1 if fail else p.returncode==0),(args,p.returncode,p.stderr))
    return p.stdout.decode('utf8')
def metadata(root,output):
    call(native,'import',root,output)
    db=sqlite3.connect(output.as_uri()+'?mode=ro',uri=True)
    try:
        check(db.execute('pragma user_version').fetchone()==(4,),'schema')
        return db.execute('select id,key,value from metadata order by id,seq').fetchall()
    finally:db.close()
check(sha(sample)=='f32ce30beb96991453e4d80acba6eb8f938deafaaea139ad9baa3416b299b4e2','sample7 SHA')
before=sha(six)
rain='//SACRAMENTO/PRECIP-INC//1Day/OBS/'
p='/GREEN RIVER/GLENFIR/FLOW//1Hour/OBS/'
a,b='1992-04-22T01:00','1992-04-22T05:00'
expected=[2411,2400,2380,2369,2359]
with tempfile.TemporaryDirectory() as d:
    root=Path(d)
    info=legacy('gage',six,hms/'Tifton_Group12.gage')
    check(info['version']==6 and info['record_count']==0 and len(info['series'])==2 and not any(x['catalog_match'] for x in info['series']),info)
    rows=metadata(hms,root/'hms.db')
    check(('tifton_group12.dss','header_version','6') in rows,'DSS6')
    check(('sample7.dss','header_version','7') in metadata(sample.parent,root/'seven.db'),'DSS7')
    check([v for _,k,v in rows if k=='dss pathname']==[x['path'] for x in info['series']],'gage references')
    ras=metadata('fixtures/RAS/template/raw',root/'ras.db')
    check(('template.g01','program version','6.60') in ras and ('template.prj','unit_system','si units') in ras,ras)
    shp={k:v for _,k,v in metadata('fixtures/GIS/world/raw',root/'gis.db')}
    check(shp['shape_records']=='246' and shp['shape_type']=='5' and float(shp['xmin'])==-180,shp)
    cat=call(worker,'catalog',sample).splitlines()
    check(len(cat)==597 and any('/GREEN RIVER/GLENFIR/FLOW/' in x for x in cat),'catalog')
    series=call(worker,'read',sample,p,a,b).splitlines()
    check(series[0].startswith('meta\tCFS\tINST-VAL') and series[1:]==[f'{i*3600}\t{x}' for i,x in enumerate(expected)],series)
    check(legacy('read',sample,p,a,b)['values']==expected,'independent source values')
    vol=float(call(worker,'volume',sample,p,a,b).split()[0])
    check(math.isclose(vol, sum((x+y)*1800 for x,y in zip(expected,expected[1:]))*.028316846592,rel_tol=1e-14),vol)
    check('0\tNA' in call(worker,'read',sample,p,'1992-04-22T00:00',a),'missing')
    call(worker,'volume',sample,p,'1992-04-22T00:00',a,fail=True)
    data=call(worker,'read',sample,rain,'2005-01-01T00:00','2005-01-04T00:00').splitlines()
    check('PER-CUM' in data[0] and [round(float(x.split()[1]),2) for x in data[1:]]==[.54,.01,.76,.25],data)
    call(worker,'catalog',six,fail=True)
    vals=root/'流量.txt';vals.write_text('\n'.join(map(str,expected)))
    dest=root/'独立回读.dss'
    args=(worker,'write',dest,p,a,'CFS','INST-VAL','UTC',vals)
    call(*args)
    check(legacy('read',dest,p,a,b)['values']==expected,'DSS7 cross read')
    check(call(worker,'read',dest,p,a,b).splitlines()[1:]==series[1:],'time and values')
    digest=sha(dest);call(*args,fail=True);check(sha(dest)==digest,'overwrite')
    dest6=root/'six.dss'
    check(legacy('write6',dest6,p,a,'CFS','INST-VAL',vals)['version']==6,'dss6 write')
    check(legacy('read',dest6,p,a,b)['values']==expected,'DSS6')
    check(sha(six)==before,'source modified')
    vals.write_text('1.23456789012345\n2.0\n3.0')
    precision=root/'precision.dss'
    call(worker,'write',precision,p,a,'CFS','INST-VAL','UTC',vals)
    check(legacy('read',precision,p,a,'1992-04-22T03:00')['values'][0]==1.23456789012345,'double cross-read')
    vals.write_text('NaN\n')
    bad=root/'bad.dss'
    call(worker,'write',bad,p,a,'CFS','INST-VAL','UTC',vals,fail=True)
    check(not bad.exists(),'rejected output')
    print('M1 PASS',len(cat),'physical records, volume',vol,'m3, GIS',shp['shape_records'])
