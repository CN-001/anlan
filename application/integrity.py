"""Resolve each HDF column and GeoPackage station to exactly one database UUID."""
import sqlite3,json
from contextlib import closing
import h5py,fiona
from application.vault import stable

def validate(work,m,db,meta):
    aliases=meta['aliases']
    with closing(sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True)) as c:
        if c.execute('pragma integrity_check').fetchone()!=('ok',):raise ValueError('工程数据库校验失败')
        if dict(c.execute("select alias,uid from objects where kind='section'"))!=aliases:raise ValueError('对象 ID 清单不匹配')
        if c.execute('select 1 from revisions r left join objects o on o.uid=r.object_id where o.uid is null or r.source!=? limit 1',(meta['files']['reference.hdf'],)).fetchone():raise ValueError('孤立修订')
    with h5py.File(next(work.glob('reference-v1-*.h5'))) as snap,fiona.open(m.geo,layer='cross_sections') as src:
        keys=list(snap['id'].asstr()[:])
        if len(aliases)!=len(keys) or len(set(aliases.values()))!=len(keys):raise ValueError('断面数不匹配')
        for j,(row,key) in enumerate(zip(src,keys,strict=True)):
            if key!=m.uid(j) or row.properties['station']!=m.rs[j] or aliases.get(key)!=stable(meta['project'],key):raise ValueError('空间对象与时间序列错位')

