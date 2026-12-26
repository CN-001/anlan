from pathlib import Path
import sys, tempfile, subprocess, sqlite3, struct, csv
def run(*args):
    return subprocess.run(args,capture_output=True,check=True).stdout.decode('utf8')
with tempfile.TemporaryDirectory() as d:
    tmp=Path(d);root=tmp/'项目';root.mkdir()
    names=[('Lake.SHP','LAKE.DBF'),('河Flow.SHp','河FLOW.dbF'),('Ä.shp','Ä.Dbf')]
    for shp,dbf in names:
        (root/shp).write_bytes(struct.pack('>i20xi',9994,50)+struct.pack('<ii64x',1000,1))
        (root/dbf).touch()
    out=tmp/'清单.csv'
    run(sys.executable,'extensions/G01/main.py',str(root),'--shp-csv',str(out))
    py={r['shp']:r['dbf'] for r in csv.DictReader(out.read_text(encoding='utf8').splitlines())}
    run(sys.argv[1],'import',str(root),str(tmp/'a.db'))
    db=sqlite3.connect(tmp/'a.db')
    try:
        cpp=dict(db.execute("select a.name,b.name from links l join files a on l.src=a.id join files b on l.dst=b.id where l.status='ok'"))
    finally:db.close()
    if not py==cpp==dict(names):raise RuntimeError((py,cpp))
    print("path matrix PASS")
