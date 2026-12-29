"""Conservative one-field changes in a new, verified sibling project tree."""
from pathlib import Path
from domain.project import digest
import re,os,math,tempfile,shutil

def locate(file,station):
    raw=file.read_bytes()
    if file.suffix.lower()=='.basin':
        heads=list(re.finditer(rb'(?m)^Subbasin: *([^\r\n]+)',raw))
        kind='area'
    elif re.fullmatch(r'\.g\d\d',file.suffix.lower()):
        heads=list(re.finditer(rb'(?m)^Type RM Length L Ch R =\s*1\s*,([^,\r\n]+)',raw))
        kind='n'
    else:raise ValueError('未支持的文件')
    candidates=[m for m in heads if m[1].strip()==station.encode('ascii')]
    if len(candidates)!=1:raise ValueError('目标不唯一')
    start=candidates[0].end()
    if kind=='area':
        end=re.search(rb'(?m)^End:',raw[start:])
        if not end:raise ValueError('缺少流域结束标识')
        hits=list(re.finditer(rb'(?m)^ +Area: +([0-9.]+) *\r?$',raw[start:start+end.start()]))
        if len(hits)!=1:raise ValueError('面积字段异常')
        a,b=hits[0].span(1);a+=start;b+=start
    else:
        end=re.search(rb'(?m)^Type RM Length',raw[start:])
        block=raw[start:start+end.start()] if end else raw[start:]
        hits=list(re.finditer(rb'(?m)^#Mann= *3 *, *(?:0|-1) *, *0 *\r?\n([^\r\n]+)',block))
        if len(hits)!=1 or len(hits[0][1])!=72:raise ValueError('仅支持单行三分区固定宽度')
        a=start+hits[0].start(1)+32;b=a+8
    return raw,a,b,kind

def change(file,station,value,dest):
    file=Path(file).resolve();dest=Path(dest).resolve()
    if dest.exists() or dest.is_relative_to(file.parent) or not math.isfinite(value) or value<=0:raise ValueError('输出路径或数值无效')
    raw,a,b,kind=locate(file,station)
    old=float(raw[a:b])
    text=str(value).encode()
    if kind=='n':
        if len(text)>8:raise ValueError('字段溢出')
        text=text.rjust(8)
    if not re.fullmatch(rb' *[0-9]+(?:\.[0-9]+)?',text):raise ValueError('数字格式不支持')
    entries=list(file.parent.rglob('*'))
    if any(f.is_symlink() or f.is_junction() for f in entries):raise ValueError('副本包含链接')
    hashes={f.relative_to(file.parent):digest(f) for f in entries if f.is_file()}
    with tempfile.TemporaryDirectory(dir=dest.parent) as td:
        tmp=Path(td)/'project';shutil.copytree(file.parent,tmp)
        out=tmp/file.name;out.write_bytes(raw[:a]+text+raw[b:])
        read,c,d,_=locate(out,station)
        if float(read[c:d])!=value or read[:c]!=raw[:a] or read[d:]!=raw[b:]:raise ValueError('修改后读回不一致')
        for rel,h in hashes.items():
            if digest(file.parent/rel)!=h or (rel!=Path(file.name) and digest(tmp/rel)!=h):raise ValueError('副本其他文件发生变化')
        os.rename(tmp,dest)
    return dict(file=file.name,object=station,field=kind,before=old,after=value,files=len(hashes),source=hashes[Path(file.name)],output=digest(dest/file.name),native='untested')
