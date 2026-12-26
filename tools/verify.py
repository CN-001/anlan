"""Independent SQLite reader. No JS implementation or derived expectations."""
import json, sqlite3, subprocess, sys, tempfile, pathlib, hashlib
P=pathlib.Path
exe=P(sys.argv[1]).resolve()
def run(*args,ok=True):
    p=subprocess.run([str(exe),*map(str,args)],capture_output=True)
    if (p.returncode==0)!=ok: raise RuntimeError((args,p.stderr))
    return p.stdout.decode()
def check(cond,where):
    if not cond: raise RuntimeError(str(where))
def verify(case,tmp):
    c=json.loads((case/'case.json').read_text(encoding='utf-8-sig'))
    raw=case/'raw'
    tifton=case.resolve().parent==P('fixtures/HMS').resolve() and case.name in ('H-001','H-002','H-003')
    if tifton:
        hashes=json.loads((case.parent/'sha256.json').read_text())
        removed={'H-002':'Tifton_Group12.dss','H-003':'CASE_4.basin'}.get(case.name)
        if removed: del hashes[removed]
        check(raw.is_dir(),f'Missing required HMS fixture: {raw}')
        check({f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in raw.iterdir()}==hashes,('fixture drift',case))
    db=tmp/'项目.db' 
    run('import',raw,db)
    run('import',raw,db,ok=False)
    run('inspect',db)
    conn=sqlite3.connect(db.as_uri()+'?mode=ro',uri=True)
    try:
        check(conn.execute('pragma integrity_check').fetchone()==('ok',),case)
        files={k:(name,t) for k,name,t in conn.execute('select * from files')}
        check(set(x[0] for x in files.values())=={p.relative_to(raw).as_posix() for p in raw.rglob('*') if p.is_file()},case)
        for k,(name,t) in files.items():
            digest=hashlib.sha256()
            for data, in conn.execute('select data from chunks where id=? order by seq',(k,)):digest.update(data)
            with (raw/name).open('rb') as f:
                ref=hashlib.sha256()
                for data in iter(lambda:f.read(1048576),b''):ref.update(data)
            check(digest.digest()==ref.digest(),name)
        entry=c['entry'].removeprefix('raw/').translate(str.maketrans('ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'))
        if tifton:
            project='tifton_group12.hms'
            gage='tifton_group12.gage'
            dss='tifton_group12.dss'
            state='missing' if case.name=='H-002' else 'ok'
            edges=[(project,gage,'ok'),(project,dss,state),(gage,dss,state)]
            for f in ['1970.control','tifton_hyetograph.met','tifton.basin']+[f'tifton_{i}.basin' for i in range(2,5)]+[f'case_{i}.basin' for i in range(1,5)]:
                edges.append((project,f,'missing' if case.name=='H-003' and f=='case_4.basin' else 'ok'))
            actual_edges=list(conn.execute("select src,dst,status from links where status!='external'"))
            check(sorted(actual_edges)==sorted(edges),('Tifton dependency mismatch',actual_edges))
        todo=[entry];seen=set();issues=[]
        while todo:
            src=todo.pop()
            if src in seen: continue
            seen.add(src)
            for dst,status,ref in conn.execute('select dst,status,raw from links where src=?',(src,)):
                if status=='ok':todo.append(dst)
                else: issues.append('!'.join([src,status,dst if status=='missing' else ref.replace(chr(92),'/')]))
        actual=dict(type=files[entry][1],members=sorted(seen),issues=sorted(issues))
        check(actual==c['expected'],(case,actual,c['expected']))
        print(c['id'],'PASS',len(files),'files')
    finally:conn.close()
for directory in sys.argv[2:] or ['examples/hms','examples/ras','examples/gis']:
    with tempfile.TemporaryDirectory() as d: verify(P(directory),P(d))
with tempfile.TemporaryDirectory() as d:
    root=P(d)
    csv=root/'流量.csv'
    csv.write_text('seconds,instant_m3_s\n0,0\n60,10\n120,0\n')
    check(run('volume',csv).strip()=='600 m3','integration')
    csv.write_text('seconds,instant_m3_s\n0,0\n0,1\n')
    run('volume',csv,ok=False)
    raw=root/'raw';raw.mkdir()
    (raw/'河.hms').write_text('Project: x\n Filename: 降雨.gage\n Filename: ../escape\n',encoding='utf8')
    (raw/'降雨.gage').write_text('DSS File: test.dss\n')
    (raw/'test.dss').write_bytes(bytes(range(256))*9000)
    (root/'case.json').write_text(json.dumps(dict(id='unicode/chunk',entry='raw/河.hms',expected=dict(type='HEC-HMS',members=sorted(['河.hms','降雨.gage','test.dss']),issues=['河.hms!outside!../escape']))))
    verify(root,root)
    alias=root/'aliases'
    alias.mkdir()
    (alias/'a.hms').write_text('Project: X\n DSS  File\tName: "A D.dss"\n DSS Filename: b.dss\n DSS File: c.dss\n DSS Pathname: /A/B/C/D/E/F/\n')
    (alias/'a.gage').write_text('Gage Manager: unrelated\n')
    run('import',alias,root/'aliases.db')
    con=sqlite3.connect(root/'aliases.db')
    check(sorted(con.execute('select dst,status from links'))==[(n,'missing') for n in ['a d.dss','b.dss','c.dss']], 'aliases or unrelated gage')
    con.close()
    encoded=root/'gb' 
    encoded.mkdir()
    (encoded/'cn.hms').write_bytes('Project: cn\n Filename: 降雨.gage\n'.encode('gb18030'))
    (encoded/'降雨.gage').write_bytes(b'')
    run('import',encoded,root/'cn.db')
    check('降雨.gage\tok' in run('inspect',root/'cn.db'),'GB18030')
    (raw/'q.flow.csv').write_text('seconds,instant_m3_s\n0,0\n60,10\n120,0\n')
    run('import',raw,root/'flow.db')
    check('hydro.volume/2' in run('inspect',root/'flow.db'),'run missing')
    db=sqlite3.connect(root/'flow.db')
    check(db.execute("select object,algorithm,total,unit from runs").fetchall()==[('q.flow.csv','hydro.volume/2',600,'m3')],'stored result')
    db.close()
    (raw/'bad.shp').write_bytes(b'bad')
    run('import',raw,root/'broken.db',ok=False)
    check(not (root/'broken.db').exists(),'rollback')
    print('CSV, duplicate time, rollback PASS')
