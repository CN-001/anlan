from pathlib import Path
import sqlite3,hashlib,math,json
from contextlib import closing
ROOT=Path(__file__).resolve().parents[1]
def digest(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
class Project:
    def __init__(self,folder,source):
        self.folder=Path(folder)
        self.folder.mkdir(exist_ok=True,parents=True)
        self.db=self.folder/'project.sqlite'
        self.key=digest(source)
        with closing(sqlite3.connect(self.db)) as db,db:
            db.execute("CREATE TABLE IF NOT EXISTS revisions(id INTEGER PRIMARY KEY, source TEXT, object_id TEXT, values_json TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP)")
            db.execute("CREATE INDEX IF NOT EXISTS object_version ON revisions(source,object_id,id)")
    def save(self,uid,values):
        if len(values)!=3 or not all(math.isfinite(x) and x>0 for x in values):raise ValueError('糙率必须是正数')
        with closing(sqlite3.connect(self.db)) as db,db:
            return db.execute('INSERT INTO revisions(source,object_id,values_json) VALUES(?,?,?)',(self.key,uid,json.dumps(values))).lastrowid
    def load(self,uid,default):
        with closing(sqlite3.connect(self.db)) as db:
            row=db.execute('SELECT values_json FROM revisions WHERE source=? AND object_id=? ORDER BY id DESC LIMIT 1',(self.key,uid)).fetchone()
            return json.loads(row[0]) if row else default

