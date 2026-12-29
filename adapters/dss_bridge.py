"""Legacy DSS6 and independent heclib readback worker. Run in its own process."""
import datetime as dt, json, sys, math, shutil, tempfile, os, re
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'build/legacy'))
from pydsstools._lib import core_heclib as lib
lib.setMessageLevel(0,0)

def step(path):
    fields=path.split('/')
    if len(fields)!=8 or fields[0] or fields[-1] or fields[4] or not path.isascii():raise ValueError('invalid path')
    return {'1MIN':1,'5MIN':5,'10MIN':10,'15MIN':15,'30MIN':30,'1HOUR':60,'6HOUR':360,'1DAY':1440}[fields[5].upper()]

def stamp(t):
    return f"{t.day:02d}{'JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC'.split()[t.month-1]}{t.year:04d}",t.strftime('%H%M')

MISSING=-3.4028234663852886e38
def observation(x):
    v=float(x)
    if v==MISSING:return None
    if not math.isfinite(v) or abs(v)>=1e30:raise ValueError('out-of-range DSS observation')
    return v

def read(h,path,a,b):
    minutes=step(path)
    n,extra=divmod(int((b-a).total_seconds()),minutes*60)
    if extra or not 0<=n<100000:raise ValueError('window')
    s=h.read_window(path,*stamp(a),*stamp(b),0,2)
    if s.empty or list(s.pytimes)!=[a+dt.timedelta(minutes=i*minutes) for i in range(n+1)]:raise ValueError('time mismatch or empty')
    return dict(version=h.version,units=s.units,type=s.type,values=[observation(x) for x in s.values],start=a.isoformat(),minutes=minutes)

def run(cmd,filename,*args):
    file=Path(filename).absolute()
    if cmd.startswith('write') and os.path.lexists(file):raise FileExistsError(file)
    with tempfile.TemporaryDirectory() as folder:
        copy=Path(folder)/'local.dss'
        if cmd in ('write6','write7'):
            version=int(cmd[-1])
            path,start,unit,kind,source=args
            if file.exists() or file.is_symlink():raise FileExistsError(file)
            a=dt.datetime.strptime(start,'%Y-%m-%dT%H:%M')
            values=[float(x) for x in Path(source).read_text('utf-8-sig').splitlines()]
            if not 0<len(values)<=100000 or not all(math.isfinite(x) and -1e30<x<1e30 for x in values):raise ValueError('invalid values')
            t=lib.TimeSeriesContainer()
            t.pathname=path;t.startDateTime=' '.join(stamp(a));t.interval=step(path)
            t.numberValues=len(values);t.units=unit;t.type=kind;t.values=values
            with lib.Open(str(copy),version) as h:h.put(t)
            with lib.Open(str(copy)) as h:
                r=read(h,path,a,a+dt.timedelta(minutes=(len(values)-1)*step(path)))
                if r['version']!=version or r['units']!=unit or r['type']!=kind or len(r['values'])!=len(values) or not all(y is not None and math.isclose(x,y,rel_tol=1e-6) for x,y in zip(values,r['values'])):raise ValueError('write mismatch')
            # No replacement even on a concurrent output collision.
            with tempfile.TemporaryDirectory(dir=file.parent) as staging:
                staged=Path(staging)/'verified.dss'
                shutil.copyfile(copy,staged)
                os.link(staged,file)
            return r
        shutil.copyfile(file,copy)
        with copy.open('rb') as f:
            if f.read(4)!=b'ZDSS':raise ValueError('not DSS')
        with lib.Open(str(copy)) as h:
            if cmd=='read':
                return read(h,args[0],*[dt.datetime.strptime(x,'%Y-%m-%dT%H:%M') for x in args[1:]])
            paths=lib.getPathnameCatalog(h,'',1).getPathnameList()
            if cmd=='catalog':return dict(version=h.version,records=paths)
            if cmd=='gage':
                text=Path(args[0]).read_text('utf-8-sig')
                refs=[]
                linked=None
                for line in text.splitlines():
                    field,_,value=line.partition(':')
                    field=' '.join(field.lower().split())
                    if field=='gage':linked=None
                    if field in ('dss file','dss filename','dss file name'):
                        linked=value.strip().strip('"').replace('\\','/').split('/')[-1]
                    if field=='dss pathname':
                        if not linked or linked.casefold()!=file.name.casefold():raise ValueError('gage references different DSS')
                        refs.append(value.strip())
                def key(s):
                    f=s.upper().split('/')
                    if len(f)!=8:raise ValueError(s)
                    return (*f[1:4],f[5].replace('MINUTE','MIN'),f[6])
                keys={key(p) for p in paths}
                return dict(version=h.version,record_count=len(paths),series=[dict(path=p,catalog_match=key(p) in keys) for p in refs])
            raise ValueError(cmd)
if __name__=='__main__':
    # Keep C/Fortran console messages separate from the JSON protocol.
    fd=os.dup(1);os.dup2(2,1)
    data=run(*sys.argv[1:])
    with os.fdopen(fd,'w',encoding='utf8') as out:json.dump(data,out,allow_nan=False)
