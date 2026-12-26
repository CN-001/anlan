"""M1.3 transactional imports, mixed DSS7 and cross-version readback."""
import hashlib,json,sqlite3,subprocess,sys,tempfile,shutil
from pathlib import Path
from contextlib import closing

hydro,dss=sys.argv[1:]
bridge=[sys.executable,'tools/dss_convert.py']
def check(ok,why):
    if not ok:raise RuntimeError(why)
def run(*args,fail=False):
    p=subprocess.run(args,capture_output=True,timeout=35)
    check(p.returncode==(1 if fail else 0),(args,p.returncode,p.stderr[-800:]))
    return p.stdout.decode()
def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

plans=Path('examples/M13')
mixed=plans/'mixed.tsv'
legacy=Path('build/legacy/pydsstools/examples/example_dss6.dss')
check(digest(legacy)=='d87c98eccb89108b70ab9c5b15f83459a43628b60a4984024b9b608f1ae56a2a','DSS6 fixture')
sources={p:digest(p) for p in [legacy,*Path('fixtures/DSS').rglob('*.dss')]}
rows=[line.split('\t') for line in mixed.read_text('utf-8-sig').splitlines()]
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    dest=root/'混合.dss'
    check(run(dss,'batch',mixed,dest).strip()=='verified\t5','mixed')
    before=digest(dest)
    run(dss,'batch',mixed,dest,fail=True)
    check(digest(dest)==before,'overwrite')
    for kind,src,path,*window in rows:
        cmd='read' if kind=='regular' else kind
        check(run(dss,cmd,dest,path,*window)==run(dss,cmd,plans/src,path,*window),path)
    six=root/'版本6.dss'
    seven=root/'版本7.dss'
    def convert(plan,v,out):
        report=json.loads(run(*bridge,plan,str(v),out))
        check(report['version']==v,v)
        return report['records']
    info=convert(plans/'regular.tsv',6,six)
    check([(r['source'],r['count'],r['max_abs_error']) for r in info]==[(7,5,0),(7,4,0)],info)
    custom=root/'custom.tsv'
    def write(lines):
        custom.write_text('\n'.join('\t'.join(row) for row in lines),'utf8')
    lines=[[k,six.name,p,a,b] for k,_,p,a,b in rows[:2]]
    write(lines)
    info=convert(custom,7,seven)
    check([r['source'] for r in info]==[6,6],'legacy read')
    for row,expected in zip(lines,[[2411,2400,2380,2369,2359],[.54,.01,.76,.25]]):
        values=run(dss,'read',seven,*row[2:]).splitlines()[1:]
        check([round(float(s.split()[1]),2) for s in values]==expected,'native readback')
    grid=root/'grid.dss'
    info=convert(plans/'grid6.tsv',7,grid)[0]
    check(info['source']==6 and info['cells']==13156 and info['profile_verified'],info)
    check(run(dss,'grid',grid,info['path']).startswith('grid\t92\t143\tFahrenheit\t2000\t13045\t'),info)
    out=root/'invalid.dss'
    for native in (True,False):
        cmd=[dss,'batch',custom] if native else [*bridge,custom,'6']
        valid=['regular',seven.name,*lines[0][2:]]
        for second in [valid[:2]+[valid[2].swapcase()]+valid[3:],
                       valid[:2]+[valid[2].replace('FLOW','ABSENT')]+valid[3:]]:
            write([valid,second])
            run(*cmd,out,fail=True)
            check(not out.exists(),'partial result')
    run(*bridge,plans/'grid6.tsv','6',out,fail=True)
    check(not out.exists(),'unsupported conversion')
    def model(folder,name):
        db=root/(name+'.db')
        run(hydro,'import',folder,db)
        return closing(sqlite3.connect(db))
    with model('fixtures/RAS/EX1/raw','ras') as db:
        check(db.execute('select count(*),min(manning),max(manning) from roughness').fetchone()==(30,.035,.07),'Manning')
        check(db.execute('select count(*) from banks where left_bank<right_bank').fetchone()==(10,),'banks')
        check(db.execute('select count(*) from sections s join roughness r on s.file=r.file and s.byte_end=r.section_end where s.point=0').fetchone()==(30,),'section keys')
    with model('fixtures/HMS/H-001/raw','hms') as db:
        check(db.execute('select variant,starts,ends from windows w join gauges g on w.file=g.file and w.gauge_end=g.byte_end').fetchall()==[('Variant-1','30 May 1970, 01:00','30 June 1970, 23:00')]*2,'HMS window')
    folder=shutil.copytree('fixtures/GIS/world/raw',root/'gis')
    with model(folder,'gis') as db:
        check(db.execute('select records,status from shape_index').fetchall()==[(246,'ok')],'SHX')
    with next(folder.glob('*.shx')).open('r+b') as f:
        f.seek(100)
        f.write(b'\0\0\0\1')
    with model(folder,'damaged') as db:
        check(db.execute('select status from shape_index').fetchone()==('mismatch',),'index mismatch')
check(all(digest(p)==h for p,h in sources.items()),'source changed')
print('M1.3 OK')
