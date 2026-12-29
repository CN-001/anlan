"""Immutable content files, one SQLite publication transaction, optimistic writers."""
import hashlib,json,os,sqlite3,tempfile,uuid,shutil
from pathlib import Path
from contextlib import closing,contextmanager
from domain.project import digest

def stable(namespace,key):
    return str(uuid.uuid5(uuid.UUID(namespace),key))

@contextmanager
def staging(root):
    # One mkdir attempt. Windows access denied must never become a tempfile retry loop.
    tmp=Path(root)/('.stage-'+uuid.uuid4().hex)
    tmp.mkdir()
    try:yield tmp
    finally:shutil.rmtree(tmp)

class Vault:
    def __init__(self,root):
        self.root=Path(root)
        self.files=self.root/'objects'
        self.files.mkdir(parents=True,exist_ok=True)
        self.catalog=self.root/'catalog.sqlite'
        if (not self.catalog.exists() or self.catalog.stat().st_size==0) and any(self.files.iterdir()):raise ValueError('工程目录缺少版本索引，请恢复备份')
        with self.connect() as c:
            c.executescript("""
            CREATE TABLE IF NOT EXISTS versions(id INTEGER PRIMARY KEY,parent INTEGER,manifest TEXT NOT NULL,checksum TEXT NOT NULL,created TEXT DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY,version INTEGER,action TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP);
            """)
    @contextmanager
    def connect(self):
        with closing(sqlite3.connect(self.catalog,timeout=10)) as c:
            c.execute('pragma synchronous=FULL')
            with c:yield c
    def head(self,c):
        row=c.execute('select version from events order by id desc limit 1').fetchone()
        return row[0] if row else None
    def path(self,key):
        if len(key)!=64 or set(key)-set('0123456789abcdef'):raise ValueError('非法对象指纹')
        return self.files/key
    def read(self,c,v):
        row=c.execute('select manifest,checksum from versions where id=?',(v,)).fetchone()
        if not row or hashlib.sha256(row[0].encode()).hexdigest()!=row[1]:raise ValueError('清单损坏')
        m=json.loads(row[0])
        for key in m['files'].values():
            if digest(self.path(key))!=key:raise ValueError('数据文件损坏')
        return m
    def current(self):
        with self.connect() as c:
            c.execute('begin immediate')
            v=self.head(c)
            if v is None:
                if c.execute('select 1 from versions limit 1').fetchone():raise ValueError('版本事件丢失')
                return None,None
            candidate=v
            while candidate:
                try:m=self.read(c,candidate)
                except (ValueError,FileNotFoundError):
                    row=c.execute('select parent from versions where id=?',(candidate,)).fetchone()
                    candidate=row[0] if row and row[0] and row[0]<candidate else None
                    continue
                if candidate!=v:c.execute("insert into events(version,action) values(?,'recover')",(candidate,))
                return candidate,m
            raise ValueError('无完整版本，保留现场，请从备份恢复')
    def rollback(self,expected,target):
        with self.connect() as c:
            c.execute('begin immediate')
            if self.head(c)!=expected:raise RuntimeError('工程已更改，请重新打开')
            self.read(c,target)
            c.execute("insert into events(version,action) values(?,'rollback')",(target,))
    def publish(self,expected,meta,changes,hook=lambda:None):
        m={**meta,'files':dict(meta.get('files',{}))}
        with staging(self.root) as td:
            for role,src in changes.items():
                tmp=Path(td)/uuid.uuid4().hex
                with open(src,'rb') as inp,tmp.open('xb') as out:
                    shutil.copyfileobj(inp,out);out.flush();os.fsync(out.fileno())
                key=digest(tmp)
                if digest(src)!=key:raise ValueError('输入在读取期间发生变化')
                try:os.link(tmp,self.path(key))
                except FileExistsError:pass
                m['files'][role]=key
        raw=json.dumps(m,ensure_ascii=False,sort_keys=True,allow_nan=False)
        with self.connect() as c:
            c.execute('begin immediate')
            if self.head(c)!=expected:raise RuntimeError('工程已更改，请重新打开')
            v=c.execute('insert into versions(parent,manifest,checksum) values(?,?,?)',(expected,raw,hashlib.sha256(raw.encode()).hexdigest())).lastrowid
            self.read(c,v)
            c.execute("insert into events(version,action) values(?,'publish')",(v,))
            hook()
        return v,m



