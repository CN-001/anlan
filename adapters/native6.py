"""Optional installed HEC Java bridge, confined to freshly staged single-record files."""
from domain.project import ROOT
from pathlib import Path
import subprocess,os,json,shutil
from application.vault import staging,digest

def _bridge(file,path,work,write=None):
    home=Path(os.getenv('HYDRO_HEC_HOME','')).resolve()
    java=home/'jre/bin/java.exe'
    if not java.exists() or not (home/'bin/javaHeclib.dll').exists():return None
    env=dict(os.environ,PATH=str(home/'bin')+os.pathsep+str(java.parent)+os.pathsep+os.environ['PATH'])
    source=work/'native6.json';result=work/'read6.json'
    if write is not None:source.write_text(json.dumps(write),'ascii')
    (work/'worker.py').write_text((ROOT/'adapters/dss6java221.py').read_text('utf-8-sig'),'ascii')
    cmd=[java,'-Dpython.cachedir.skip=true','-Djava.library.path='+str(home/'bin'),'-cp',str(home/'lib/*'),
        'org.python.util.jython','worker.py',file.resolve().relative_to(work),path,result.name]
    for extra in (([source.name],[]) if write is not None else ([],)):
        p=subprocess.run(cmd+extra,cwd=work,env=env,timeout=60,capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW)
        if p.returncode:raise ValueError('DSS6 原生元数据处理失败 '+p.stderr.decode(errors='replace')[-350:])
    actual=json.loads(result.read_text('ascii'))
    return actual

def read_native(file,path):
    # The HEC library may open files for update. Never give it the original.
    file=Path(file)
    before=digest(file)
    with staging(ROOT/'artifacts') as work:
        copy=work/'series.dss'
        shutil.copyfile(file,copy)
        if digest(copy)!=before:raise ValueError('DSS 源文件在复制中变化')
        result=_bridge(copy,path,work)
        if result is None:raise RuntimeError('缺少 HEC Java 运行环境')
        if result['count']<1 or len(result['quality']) not in (0,result['count']):raise ValueError('记录或质量码长度异常')
        return dict(result,source_sha256=before,path=path)

def attach(file,path,meta,count):
    quality=meta['quality'];zone=meta['time_zone']
    if any(type(q)!=int or not -2**31<=q<2**31 for q in quality) or not isinstance(zone,str) or not zone.isascii():
        raise ValueError('无效 DSS6 质量码或时区')
    work=file.parent.parent.resolve()
    actual=_bridge(file,path,work,dict(quality=quality,time_zone=zone))
    if actual is None:return []
    if actual['quality']!=quality or actual['time_zone']!=zone or actual['count']!=count:
        raise ValueError('DSS6 原生元数据回读不一致')
    return ['quality','time_zone']
