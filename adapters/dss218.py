"""Separate-process DSS6/7 regular series exchange, explicit companion metadata."""
from domain.project import ROOT,digest
from application.vault import staging
import json,datetime as dt,subprocess,tempfile,os,math
from pathlib import Path

def call(cmd,*args):
    r=subprocess.run([ROOT/'.dssenv/Scripts/python.exe',ROOT/'adapters/dss_bridge.py',cmd,*args],capture_output=True,timeout=90,creationflags=subprocess.CREATE_NO_WINDOW)
    if r.returncode:raise ValueError(r.stderr.decode(errors='replace')[-640:])
    return json.loads(r.stdout)

def package(destination,version,path,start,minutes,units,kind,values,metadata):
    dest=Path(destination)
    if version not in (6,7) or dest.exists() or not values or not all(math.isfinite(v) for v in values):raise ValueError('需要新目录及有限值规则序列')
    if any(len(metadata[k])!=len(values) for k in ('notes','quality') if k in metadata):raise ValueError('元数据长度不一致')
    end=(dt.datetime.strptime(start,'%Y-%m-%dT%H:%M')+dt.timedelta(minutes=minutes*(len(values)-1))).strftime('%Y-%m-%dT%H:%M')
    with staging(dest.parent) as td:
        temp=Path(td);src=temp/'values.txt';src.write_text('\n'.join(map(str,values)))
        folder=temp/'bundle';folder.mkdir();file=folder/'data.dss'
        native=['units','type','values','minutes']
        if version==7 and metadata.get('time_zone'):
            if 'quality' not in metadata or 'notes' not in metadata:raise ValueError('原生模式需要完整质量码及备注数组')
            lines=[]
            for value,q,note in zip(values,metadata['quality'],metadata['notes'],strict=True):
                if type(q)!=int or not isinstance(note,str) or len(note.encode())>120 or not -(2**31)<=q<2**31 or any(ch in note for ch in '\r\n\t\x00'):raise ValueError('原生模式仅支持120 字节以内单行 UTF-8 备注和整数质量码')
                lines.append(f'{value}\t{q}\t{note}\n')
            src.write_text(''.join(lines),encoding='utf8')
            subprocess.run([ROOT/'build/dss7.exe','write-meta',file,path,start,units,kind,metadata['time_zone'],src],check=True,capture_output=True,timeout=90,creationflags=subprocess.CREATE_NO_WINDOW)
            native+=['quality','notes','time_zone']
        else:
            call('write'+str(version),file,path,start,units,kind,src)
            if version==6 and metadata.get('time_zone') and 'quality' in metadata:
                from adapters.native6 import attach
                native+=attach(file,path,metadata,len(values))
        rec=call('read',file,path,start,end)
        if (rec['version'],rec['units'],rec['type'],rec['minutes'])!=(version,units,kind,minutes) or not all(b is not None and math.isclose(a,b,rel_tol=1e-6,abs_tol=1e-8) for a,b in zip(values,rec['values'],strict=True)):raise ValueError('DSS 回读不一致')
        report=dict(version=version,sha256=digest(file),path=path,start=start,end=end,companion=metadata,native_fields=native,max_abs=max(abs(a-b) for a,b in zip(values,rec['values'])))
        (folder/'metadata.json').write_text(json.dumps(report,allow_nan=False,ensure_ascii=False,indent=2),encoding='utf8')
        (folder/'metadata.sha256').write_text(digest(folder/'metadata.json'),encoding='ascii')
        os.rename(folder,dest)
    return report

def reopen(folder,expected_hash=None):
    d=Path(folder)
    actual=digest(d/'metadata.json')
    if (expected_hash is not None and actual!=expected_hash) or not (d/'metadata.sha256').is_file() or actual!=(d/'metadata.sha256').read_text('ascii').strip():
        raise ValueError('DSS 伴随信息缺少校验或内容已变化')
    m=json.loads((d/'metadata.json').read_text('utf8'));f=d/'data.dss'
    if digest(f)!=m['sha256']:raise ValueError('DSS 与伴随信息不匹配')
    rec=call('read',f,m['path'],m['start'],m['end'])
    if rec['version']!=m['version']:raise ValueError('DSS 版本不符')
    return rec,m['companion']
