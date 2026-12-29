from application.vault import staging
"""Read-only hydro-campus/2 ingestion. Preserve unknown fields and source bytes."""
from application.vault import Vault,stable
from domain.project import digest
from pathlib import Path
import os,fiona,json,uuid,sqlite3,tempfile,shutil
from contextlib import closing

def unique(pairs):
    obj=dict(pairs)
    if len(obj)!=len(pairs):raise ValueError('重复字段')
    return obj

def migrate(source,dest):
    source=Path(source)
    if source.suffix.lower()!='.hcamp' or source.stat().st_size>128*1024**2:raise ValueError('工程类型或大小不支持')
    raw=source.read_bytes()
    d=json.loads(raw.decode('utf-8-sig'),object_pairs_hook=unique)
    dump=lambda x:json.dumps(x,ensure_ascii=False,allow_nan=False)
    dump(d)
    if not isinstance(d,dict) or d.get('schema')!='hydro-campus/2' or not all(isinstance(d.get(k),t) for k,t in dict(name=str,mode=str,imports=dict,params=dict,layers=list,runs=list,dss=str).items()) or not set('start end path cn ratio area tc storage k x base decay steps factor transition'.split())<=d['params'].keys():
        raise ValueError('旧工程结构不完整')
    vault=Vault(dest)
    if vault.current()[0] is not None:raise FileExistsError('请使用新工程目录')
    ns=str(uuid.uuid4());warnings=[];seen=set();count=0
    if d['imports']:warnings.append('其他外部引用仅保留原路径，未解析')
    companion=None
    if d['dss']:
        link=Path(d['dss'])
        target=(source.parent/link).resolve()
        if (not link.anchor and target.is_relative_to(source.parent.resolve()) and target.is_file()
                and target.suffix.lower()=='.dss'):
            with target.open('rb') as stream:
                if stream.read(4)==b'ZDSS':companion=target
        if companion is None:warnings.append('DSS 路径未收录，需核对来源及相对位置')
    with staging(vault.root) as td:
        tmp=Path(td);original=tmp/'original.hcamp';original.write_bytes(raw)
        db=tmp/'project.sqlite';files={original.name:original,db.name:db}
        if companion:files['linked.dss']=companion
        with closing(sqlite3.connect(db)) as c,c:
            c.execute('create table metadata(key text primary key,value text)')
            c.execute('create table layers(uid text primary key,ordinal integer unique,source_id text,properties text)')
            c.execute('create table features(uid text primary key,layer text,ordinal integer,attributes text,geometry text)')
            c.executemany('insert into metadata values(?,?)',[(k,dump(v)) for k,v in d.items() if k!='layers'])
            for j,l in enumerate(d['layers']):
                key=l.get('id') or f'ordinal-{j}'
                if key in seen:raise ValueError('重复图层 ID')
                seen.add(key);uid=stable(ns,str(key))
                shapes=l['features'];attrs=l.get('attrs',[])
                if attrs and len(attrs)!=len(shapes):raise ValueError('属性数量与几何不符')
                c.execute('insert into layers values(?,?,?,?)',(uid,j,key,dump({k:v for k,v in l.items() if k not in ('features','attrs')})))
                records=[]
                for i,g in enumerate(shapes):
                    fid=stable(uid,str(i));a=dump(attrs[i] if attrs else None)
                    c.execute('insert into features values(?,?,?,?,?)',(fid,uid,i,a,dump(g)))
                    records.append(dict(geometry=dict(type='MultiLineString',coordinates=g),properties=dict(uid=fid,attributes=a)))
                if not records or l.get('kind')!=3 or not l.get('crs'):
                    warnings.append(f'图层 {j} 仅存 SQLite，未转换空间格式');continue
                path=tmp/f'layer-{j}.gpkg'
                with fiona.open(path,'w',driver='GPKG',layer='features',crs=l['crs'],schema=dict(geometry='MultiLineString',properties=dict(uid='str',attributes='str')),SPATIAL_INDEX='YES') as dst:dst.writerecords(records)
                with fiona.open(path,layer='features') as src:
                    if len(src)!=len(records) or src.crs!=fiona.crs.CRS.from_user_input(l['crs']):raise ValueError('空间转换不一致')
                    for a,b in zip(src,records):
                        if dict(a.properties)!=b['properties'] or json.loads(dump(a.geometry.coordinates))!=b['geometry']['coordinates']:raise ValueError('几何或属性不一致')
                files[path.name]=path;count+=len(records)
        if source.read_bytes()!=raw:raise ValueError('迁移时原件改变')
        return vault.publish(None,dict(schema=217,kind='hcamp',name=d['name'],project=ns,layers=len(seen),spatial_features=count,warnings=warnings),files)

def restore(dest,out):
    vault=Vault(dest);v,m=vault.current()
    if not v or m['kind']!='hcamp':raise ValueError('缺少旧工程')
    out=Path(out)
    if out.suffix.lower()!='.hcamp' or out.resolve().is_relative_to(vault.root.resolve()):raise ValueError('请在工程目录外还原 .hcamp')
    key=m['files']['original.hcamp']
    with staging(out.parent) as td:
        tmp=Path(td)/'restore'
        with vault.path(key).open('rb') as src,tmp.open('xb') as dst:
            shutil.copyfileobj(src,dst);dst.flush();os.fsync(dst.fileno())
        if digest(tmp)!=key:raise ValueError('还原校验失败')
        os.link(tmp,out)


