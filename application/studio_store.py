from application.vault import staging
import sqlite3,json,math,shutil,tempfile,uuid
from pathlib import Path
from contextlib import closing
from application.session import open_project
from application.integrity import validate
from application.vault import Vault,stable
from domain.project import ROOT,Project,digest

def readonly(path):
    return sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)

def migrate_db(old,p,m,namespace):
    aliases={m.uid(j):stable(namespace,m.uid(j)) for j in range(len(m.rs))}
    with closing(sqlite3.connect(p.db)) as c,c:
        c.execute('create table objects(uid text primary key, alias text unique, kind text)')
        c.executemany("insert into objects values(?,?,'section')",[(v,k) for k,v in aliases.items()])
        if old.is_file():
            with closing(readonly(old)) as src:
                if src.execute('pragma integrity_check').fetchone()!=('ok',):raise ValueError('旧库损坏')
                for i,source,alias,raw,created in src.execute('select id,source,object_id,values_json,created from revisions order by id'):
                    values=json.loads(raw)
                    if source!=p.key or alias not in aliases or len(values)!=3 or any(type(n) not in (int,float) or not math.isfinite(n) or not 0<n<=10 for n in values):
                        raise ValueError('旧修订无法匹配，停止迁移')
                    c.execute('insert into revisions values(?,?,?,?,?)',(i,source,aliases[alias],raw,created))
    return aliases

class Published(Project):
    def __init__(self,vault,v,meta):
        self.vault=vault;self.version=v;self.meta=meta;self.key=meta['files']['reference.hdf']
        self.db=vault.path(meta['files']['project.sqlite'])
        self.aliases=meta['aliases']
    def load(self,uid,default):
        with closing(readonly(self.db)) as c:
            row=c.execute('select values_json from revisions where object_id=? and source=? order by id desc limit 1',(self.aliases[uid],self.key)).fetchone()
            return json.loads(row[0]) if row else default
    def save(self,uid,values):
        with staging(self.vault.root) as td:
            if digest(self.db)!=self.meta['files']['project.sqlite']:raise ValueError('当前修订库已损坏，请重新打开工程')
            shutil.copyfile(self.db,Path(td)/'project.sqlite')
            p=Project(td,self.vault.path(self.key))
            rev=p.save(self.aliases[uid],values)
            self.version,self.meta=self.vault.publish(self.version,self.meta,{'project.sqlite':p.db})
            self.db=self.vault.path(self.meta['files']['project.sqlite'])
            return rev

def open_studio(root):
    root=Path(root);vault=Vault(root/'projects'/'Muncie')
    v,meta=vault.current()
    with staging(vault.root) as td:
        work=Path(td)
        if v is None:
            old=root/'workspace'
            for name in ['reference.hdf','dem.tif']:shutil.copyfile(ROOT/'samples'/name,work/name)
            marker=old/'reference.json'
            if marker.exists():
                prior=json.loads(marker.read_text())
                if prior['source']!=digest(work/'reference.hdf') or prior['terrain']!=digest(work/'dem.tif'):raise ValueError('V2 参考工程来源不一致')
            m,p=open_project(work,work)
            ns=str(uuid.uuid4())
            aliases=migrate_db(old/'project.sqlite',p,m,ns)
            files={f.name:f for f in work.iterdir() if f.is_file()}
            meta=dict(schema=217,kind='Muncie',project=ns,aliases=aliases,crs=m.crs,units=['m','m3/s','h'])
            validate(work,m,p.db,dict(meta,files={'reference.hdf':p.key}))
            v,meta=vault.publish(None,meta,files)
        else:
            for name,key in meta['files'].items():
                if Path(name).name!=name or ':' in name:raise ValueError('清单路径异常')
                if name!='project.sqlite':shutil.copyfile(vault.path(key),work/name)
            m,p=open_project(work,work)
            validate(work,m,vault.path(meta['files']['project.sqlite']),meta)
        m.source=vault.path(meta['files']['reference.hdf'])
        m.geo=vault.path(meta['files'][m.geo.name])
        return m,Published(vault,v,meta)


