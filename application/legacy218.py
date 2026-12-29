from application.vault import staging
"""Versioned legacy parameter editing; rewrite the original envelope without dropping extensions."""
from application.studio_store import readonly
from application.legacy import unique
from domain.project import digest
from contextlib import closing
from pathlib import Path
import os,json,tempfile,shutil,sqlite3,math

def modify(vault,expected,field,text):
    v,m=vault.current()
    if v!=expected or m['kind']!='hcamp':raise ValueError('当前工程版本已变化')
    with staging(vault.root) as td:
        db=Path(td)/'project.sqlite'
        shutil.copyfile(vault.path(m['files'][db.name]),db)
        with closing(sqlite3.connect(db)) as c,c:
            params=json.loads(c.execute("select value from metadata where key='params'").fetchone()[0])
            if field not in params or not isinstance(params[field],str):raise ValueError('只支持旧版字符串参数')
            bounds={'cn':(0,100),'ratio':(0,1),'area':(0,None),'tc':(0,None),'k':(0,None),'x':(0,.5),'decay':(0,1)}
            if field not in bounds:raise ValueError('该参数尚未接入编辑')
            low,high=bounds[field];n=float(text)
            if not math.isfinite(n) or n<low or (n==0 and field in ('cn','area','tc','k')) or (high is not None and n>high):raise ValueError('超出参数范围')
            params[field]=text.strip()
            c.execute("update metadata set value=? where key='params'",(json.dumps(params,ensure_ascii=False),))
        return vault.publish(v,m,{db.name:db})

def export(vault,expected,out):
    out=Path(out);v,m=vault.current()
    if v!=expected or m['kind']!='hcamp' or out.suffix.lower()!='.hcamp' or out.resolve().is_relative_to(vault.root.resolve()):raise ValueError('工程版本或目标路径无效')
    original=json.loads(vault.path(m['files']['original.hcamp']).read_text('utf-8-sig'),object_pairs_hook=unique)
    with closing(readonly(vault.path(m['files']['project.sqlite']))) as c:
        current=json.loads(c.execute("select value from metadata where key='params'").fetchone()[0])
    if original['params']!=current:
        original['params']=current
        if original['runs']:
            if '_archived_217_runs' in original:raise ValueError('历史成果字段冲突')
            original['_archived_217_runs']=original['runs'];original['runs']=[]
    with staging(out.parent) as td:
        tmp=Path(td)/'new.hcamp'
        tmp.write_text(json.dumps(original,ensure_ascii=False,allow_nan=False),encoding='utf8')
        if tmp.stat().st_size>128*1024**2 or json.loads(tmp.read_text('utf8'))!=original:raise ValueError('导出检查失败')
        os.link(tmp,out)


def portable(vault,expected,folder):
    folder=Path(folder).resolve()
    v,m=vault.current()
    if v!=expected or folder.exists() or folder.is_relative_to(vault.root.resolve()):raise ValueError('需要独立新目录和最新版本')
    with staging(folder.parent) as td:
        d=Path(td)/'portable';d.mkdir()
        project=d/'project.hcamp';export(vault,v,project)
        obj=json.loads(project.read_text('utf8'))
        if obj['imports']:raise ValueError('其他引用尚未支持便携发布')
        if obj['dss']:
            key=m['files'].get('linked.dss')
            if not key:raise ValueError('缺少已验证的相对 DSS 引用')
            shutil.copyfile(vault.path(key),d/'series.dss')
            if digest(d/'series.dss')!=key:raise ValueError('DSS 指纹不一致')
            obj['dss']='series.dss'
            project.write_text(json.dumps(obj,ensure_ascii=False,allow_nan=False),encoding='utf8')
        if json.loads(project.read_text('utf8'))!=obj:raise ValueError('便携副本验证失败')
        os.rename(d,folder)
