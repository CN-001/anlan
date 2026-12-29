"""Opaque project trees. Never follow links or execute imported code."""
from pathlib import Path
import os,shutil
from application.vault import Vault,staging,digest

def capture(entry,store):
    entry=Path(entry).absolute()
    root=entry.parent
    store=Path(store).resolve()
    if entry.suffix.lower() not in ('.hms','.prj') or not entry.is_file():
        raise ValueError('请选择 HMS 或 RAS 工程入口')
    if root.resolve().is_relative_to(store) or store.is_relative_to(root.resolve()):
        raise ValueError('归档目录必须与源目录分离')
    files={}
    def check(p):
        if p.is_symlink() or p.is_junction():raise ValueError('目录含链接')
        if p.is_dir():
            for child in p.iterdir():check(child)
        elif p.is_file():files[p.relative_to(root).as_posix()]=p
        else:raise ValueError('非普通文件')
    check(root)
    return Vault(store).publish(None,dict(kind='tree220',entry=entry.name),files)

def restore(store,out):
    out=Path(out).absolute()
    if out.exists() or out.resolve().is_relative_to(Path(store).resolve()):raise ValueError('请选择独立的新目录')
    vault=Vault(store)
    _,m=vault.current()
    if not m or m.get('kind')!='tree220':raise ValueError('无工程归档')
    with staging(out.parent) as tmp:
        tree=tmp/'tree';tree.mkdir()
        for name,key in m['files'].items():
            if ':' in name or Path(name).anchor or '..' in Path(name).parts:raise ValueError('非法相对路径')
            target=tree/name
            target.parent.mkdir(parents=True,exist_ok=True)
            with vault.path(key).open('rb') as src,target.open('xb') as dest:shutil.copyfileobj(src,dest)
            if digest(target)!=key:raise ValueError('导出校验失败')
        if m['entry'] not in m['files']:raise ValueError('缺少工程入口')
        os.rename(tree,out)
    return out/m['entry']
