import json,re,os,shutil,tempfile
from pathlib import Path
from domain.project import digest
import fiona
from rasterio.warp import transform

def sections(path):
    with fiona.open(path,layer='cross_sections') as src:
        features=[]
        for row in src:
            x,y=transform(src.crs,'EPSG:4326',*zip(*row.geometry.coordinates))
            features.append(dict(attributes=dict(station=row.properties['station']),geometry=dict(paths=[list(zip(x,y))])))
    return dict(geometryType='esriGeometryPolyline',spatialReference=dict(wkid=4326),fields=[dict(name='station',alias='station',type='esriFieldTypeString',length=64)],features=features)

def patch_copy(entry,output,title):
    """Only modify one existing ASCII title. No path rewrites or source edits."""
    entry=Path(entry).resolve();dest=Path(output).resolve()
    if dest.exists() or dest.is_relative_to(entry.parent):raise ValueError('需要独立的新目录')
    tag={'.hms':b'Project: ','.prj':b'Proj Title='}[entry.suffix.lower()]
    if not re.fullmatch(r'[a-zA-Z0-9 _-]{1,64}',title):raise ValueError('仅支持 ASCII 标题')
    files=list(entry.parent.rglob('*'))
    if any(f.is_symlink() or f.is_junction() for f in files):raise ValueError('目录包含链接')
    hashes={p.relative_to(entry.parent):digest(p) for p in files if p.is_file()}
    raw=entry.read_bytes()
    rx=re.compile(b'^'+re.escape(tag)+b'[^\r\n]*',re.M)
    if len(rx.findall(raw))!=1:raise ValueError('标题不唯一')
    updated=rx.sub(tag+title.encode(),raw)
    with tempfile.TemporaryDirectory(dir=dest.parent) as td:
        work=Path(td)/'copy'
        shutil.copytree(entry.parent,work)
        (work/entry.name).write_bytes(updated)
        for rel,key in hashes.items():
            if digest(entry.parent/rel)!=key or ((work/rel).read_bytes()!=updated if rel==Path(entry.name) else digest(work/rel)!=key):raise ValueError('副本校验失败')
        os.rename(work,dest)
    return dict(files=len(hashes),source=hashes[Path(entry.name)],output=digest(dest/entry.name),native_reopen='untested',external_references='unverified')

