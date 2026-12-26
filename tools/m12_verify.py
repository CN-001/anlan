"""Cross-read the actual output files through the separately built legacy heclib."""
import hashlib, json, sqlite3, subprocess, sys, tempfile, shutil, struct
from pathlib import Path
from dss_bridge import lib
import numpy as np
native,worker=sys.argv[1:]
def check(ok,message):
    if not ok:raise RuntimeError(message)
def run(*cmd,fail=False):
    p=subprocess.run(cmd,capture_output=True,timeout=45)
    check(p.returncode==(1 if fail else 0),(cmd,p.returncode,p.stderr))
    return p.stdout.decode()
def digest(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def snapshot(src,tag,p,tmp):
    copy=tmp/'legacy.dss'
    shutil.copyfile(src,copy)
    with lib.Open(str(copy)) as h:
        if tag=='paired':
            record=h.read_pd(p)
            x,y,labels=record.get_data()
            return [np.asarray(x).copy(),np.asarray(y).copy(),labels,record.independent_units,record.dependent_units]
        if tag=='events':
            s=h.read_window(p,'01JAN1990','0000','01JAN2000','0000',0,2)
            return [list(s.pytimes),s.values.copy(),s.units,s.type]
        grid=lib.SpatialGridStruct()
        h.read_grid(p,grid,1)
        fields=[grid.cols,grid.rows,grid.cellsize,grid.units,grid.crs]
        return [np.asarray(grid._get_mview()).copy()]+[v() if callable(v) else v for v in fields]
def model(tmp,folder):
    db=tmp/'项目.db'
    run(native,'import',folder,db)
    con=sqlite3.connect(db.as_uri()+'?mode=ro',uri=True)
    try:
        check(con.execute('pragma user_version').fetchone()==(4,),'schema')
        if 'EX1' in folder:
            rows=con.execute('select river,reach,station,distance,elevation from sections order by byte_end,point').fetchall()
            check(len(rows)==80 and len(set(r[:3] for r in rows))==10 and rows[0]==('Butte Cr.','Tributary','0.2',210,90) and rows[-1][-2:]==(385.33,89),'EX1 points')
            check(con.execute('select count(*),max(discharge) from flows').fetchone()==(12,7000),'profiles')
            check(set(con.execute("select actual_name from resolved_links where status='ok'"))=={('EX1.F01',),('EX1.P01',),('EX1.g01',)},'actual names')
        elif 'HMS' in folder:
            check(con.execute("select gauge,units,kind from gauges order by byte_end").fetchall()==[('Gage 74006','CFS','INST-VAL'),('Gage 38','IN','INST-CUM')],'gauge binding')
        else:
            check(con.execute("select shapes,attributes,offsets from layer_counts").fetchone()==('246','246','246'),'GIS counts')
            shp=next(Path(folder).glob('*.shp')).read_bytes()
            shx=next(Path(folder).glob('*.shx')).read_bytes()
            parts=vertices=0
            for offset,length in struct.iter_unpack('>ii',shx[100:]):
                start=offset*2+8
                runs,n=struct.unpack_from('<ii',shp,start+36)
                check(length*2==44+4*runs+16*n,'SHX geometry')
                parts+=runs;vertices+=n
            meta=dict(con.execute("select key,value from metadata"))
            check((int(meta['parts']),int(meta['vertices']))==(parts,vertices),'SHP layout')
            print('GIS parts, vertices',parts,vertices)
    finally:con.close()

for folder in ['fixtures/RAS/EX1/raw','fixtures/HMS/H-001/raw','fixtures/GIS/world/raw']:
    with tempfile.TemporaryDirectory() as tmp:model(Path(tmp),folder)
for name,sha in json.loads(Path('fixtures/RAS/EX1/sha256.json').read_text()).items():
    check(digest(Path('fixtures/RAS/EX1/raw')/name)==sha,'EX1 drift')
for cmd,rel,p,sha in [
 ('paired','sample7/raw/sample7.dss','/MY BASIN/DEER CREEK/STAGE-FLOW///USGS/','f32ce30beb96991453e4d80acba6eb8f938deafaaea139ad9baa3416b299b4e2'),
 ('events','all/raw/examples-all-data-types.dss','/irregular-time-series/FAIR OAKS CA/FLOW-ANNUAL PEAK//IR-Century/USGS/','e7942e307a48a42f0c0162af278d4bc64121ba038a02792183d6535c80d76e5a'),
 ('grid','all/raw/grid-example.dss','/grid/EAU GALLA RIVER/SNOW MELT/02FEB2020:0600/03FEB2020:0600/SHG-SNODAS/','d913fd5cc182dcdb0f349b682bc1d0046c89a41b4bbeccfe4cc95fa82958dc0d')]:
    with tempfile.TemporaryDirectory() as folder:
        tmp=Path(folder);src=Path('fixtures/DSS')/rel;out=tmp/'新建.dss'
        check(digest(src)==sha,'source digest')
        args=[worker,cmd,src,p]
        if cmd=='events':args+=['1990-01-01T00:00','2000-01-01T00:00']
        view=run(*args,out)
        before=snapshot(src,cmd,p,tmp);after=snapshot(out,cmd,p,tmp)
        for x,y in zip(before,after):np.testing.assert_array_equal(x,y)
        if cmd=='paired':check(before[0].size==34 and before[1].max()==13600,'rating')
        if cmd=='events':check(len(before[0])==10 and max(before[1])==117000,'events')
        if cmd=='grid':check(before[0].size==588 and before[1:3]==[21,28],'grid')
        check(run(worker,cmd,out,p,*args[4:])==view,'reopened view mismatch')
        old=digest(out);run(*args,out,fail=True)
        check(old==digest(out) and sha==digest(src),'overwrite')
        bad=tmp/'invalid.dss'
        if cmd=='events':
            run(worker,cmd,src,p,args[5],args[4],bad,fail=True)
        else:
            run(worker,cmd,src,'invalid',bad,fail=True)
        check(not bad.exists(),'rejected item was published')
        print(view.splitlines()[0],'verified')
