"""Content-addressed SQLite BVH cache. Geometry in the project is authoritative."""
import hashlib,json,sqlite3,tempfile,os
from pathlib import Path

class DiskIndex:
    def __init__(self,layer,base,builder):
        sha=hashlib.sha256()
        for parts in layer['features']:
            sha.update(json.dumps(parts,separators=(',',':'),allow_nan=False).encode())
        base.mkdir(parents=True,exist_ok=True)
        path=base/(sha.hexdigest()+'.sqlite')
        if not path.exists():
            fd,tmp=tempfile.mkstemp(dir=base)
            os.close(fd)
            try:
                tree=builder(layer)
                db=sqlite3.connect(tmp)
                try:
                    with db:
                        db.execute('CREATE TABLE nodes(id INTEGER PRIMARY KEY, body TEXT NOT NULL)')
                        def store(node,i):
                            box,a,b=node
                            if b is not None:
                                store(a,i*2);store(b,i*2+1)
                            db.execute('INSERT INTO nodes VALUES (?,?)',(i,json.dumps([box,None if b is not None else a])))
                        if tree.root:store(tree.root,1)
                finally:db.close()
                if not path.exists():os.replace(tmp,path)
            finally:Path(tmp).unlink(missing_ok=True)
        self.db=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)
        self.path=path
    def query(self,x,y,r):
        def hit(b):return b[0]<=x+r and b[1]>=x-r and b[2]<=y+r and b[3]>=y-r
        out=[];stack=[1]
        while stack:
            i=stack.pop()
            row=self.db.execute('SELECT body FROM nodes WHERE id=?',(i,)).fetchone()
            if not row:
                if i==1:break
                raise ValueError('空间索引不完整')
            box,leaf=json.loads(row[0])
            if hit(box):
                if leaf is None:stack.extend((2*i,2*i+1))
                else:out.extend(p[4] for p in leaf if hit(p))
        return sorted(out,reverse=True)
    def close(self):self.db.close()

def map_index(layer):
    from layers27 import Index
    if len(layer['features'])>=4096:
        try:
            base=Path(os.getenv('LOCALAPPDATA') or tempfile.gettempdir())/'HydroCampus'/'BVH1'
            return DiskIndex(layer,base,Index)
        except (OSError,sqlite3.Error):pass
    return Index(layer)

