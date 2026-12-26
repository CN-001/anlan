"""Desktop services. Keep all native and DSS work outside the Tk event loop."""
import csv,datetime as dt,io,json,math,os,sqlite3,subprocess,sys,tempfile,threading
from pathlib import Path
from contextlib import closing
from ex1 import scenario
import compound as C
ROOT=Path(__file__).resolve().parents[1]
BUILD=ROOT/'build'
HYDRO=BUILD/'hydro.exe'
BRIDGE=ROOT/'tools/dss_bridge.py'
PY=Path(sys.executable).with_name('python.exe')
RAIN='/GREEN RIVER/GLENFIR/PRECIP-INC//1Hour/OBS/'
DEFAULTS=dict(start='1992-04-22T01:00',end='1992-04-26T00:00',path=RAIN,cn='85',ratio='0.2',area='10',
              tc='3',storage='2',k='1',x='0.2',base='2',decay='0.98',steps='6',factor='1',transition='1.32')
def project(name):
    return dict(schema='hydro-campus/2',name=name,params=DEFAULTS.copy(),imports={},layers=[],runs=[],dss='',mode='双支流教学')
def save(path,obj,new=False):
    path=Path(path)
    if path.suffix.lower()!='.hcamp' or path.is_symlink():raise ValueError('请使用 .hcamp 工程文件')
    data=json.dumps(obj,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()
    if len(data)>128*1024**2:raise ValueError('工程超过 128 MB，请先移除旧成果')
    with tempfile.TemporaryDirectory(dir=path.parent) as t:
        f=Path(t)/'snapshot';f.write_bytes(data)
        if new:os.link(f,path)
        else:os.replace(f,path)
def open_project(path):
    p=Path(path)
    if p.suffix.lower()!='.hcamp' or p.stat().st_size>128*1024**2:raise ValueError('工程类型或大小不支持')
    o=json.loads(p.read_text('utf-8-sig'))
    if not isinstance(o,dict) or o.get('schema')!='hydro-campus/2' or not project('').keys()<=o.keys():raise ValueError('工程格式不符')
    if not isinstance(o['imports'],dict) or not isinstance(o['params'],dict) or not DEFAULTS.keys()<=o['params'].keys():raise ValueError('参数格式不符')
    if not all(isinstance(o[k],list) for k in ('runs','layers')):raise ValueError('数据格式不符')
    return o
def series(rows,x,y,unit,label,**extra):
    return dict(label=label,x=x,y=y,unit=unit,rows=rows,**extra)
def values(record):
    return [float(r[record['y']]) for r in record['rows'] if r[record['y']] is not None]
def group(rows,x,keys,fields):
    batches={}
    for r in rows:
        label=' / '.join(str(r[k]) for k in keys)
        batches.setdefault(label,[]).append(r)
    return [series(data,x,y,u,label+' · '+name) for label,data in batches.items() for y,u,name in fields]
def tsv(text):return list(csv.DictReader(io.StringIO(text),delimiter='\t'))
def fnum(x):
    n=float(x)
    if not math.isfinite(n):raise ValueError('参数须为有限数值')
    return n
class Job:
    def __init__(self):
        self.cancelled=threading.Event();self.proc=None
    def cancel(self):
        self.cancelled.set()
        if self.proc and self.proc.poll() is None:self.proc.terminate()
    def call(self,*cmd,data=None):
        if self.cancelled.is_set():raise InterruptedError()
        self.proc=p=subprocess.Popen(cmd,cwd=ROOT,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
            creationflags=subprocess.CREATE_NO_WINDOW,text=True,encoding='utf8',errors='replace')
        if self.cancelled.is_set():p.terminate()
        try:out,err=p.communicate(data,timeout=300)
        except subprocess.TimeoutExpired:
            p.kill();p.communicate();raise
        finally:self.proc=None
        if self.cancelled.is_set():raise InterruptedError()
        if p.returncode:raise ValueError(err.strip()[-600:] or '计算失败，请核对参数与输入')
        return out
    def bridge(self,*args):return json.loads(self.call(PY,BRIDGE,*args))
    def read(self,file,p):
        d=self.bridge('read',file,p['path'],p['start'],p['end'])
        rows=[dict(end_s=i*d['minutes']*60,value=v) for i,v in enumerate(d['values'])]
        return [series(rows,'end_s','value',d['units'],p['path'],kind=d['type'],start=d['start'],minutes=d['minutes'])]
    def write(self,record,file,version,path,start,kind):
        rows=record['rows']
        if record['x']!='end_s' or len(rows)<2:raise ValueError('仅可写出两点以上的规则时间序列')
        times=[float(r['end_s']) for r in rows]
        interval=times[1]-times[0]
        tag={60:'1MIN',300:'5MIN',600:'10MIN',900:'15MIN',1800:'30MIN',3600:'1HOUR',21600:'6HOUR',86400:'1DAY'}.get(interval)
        if not tag or any(abs(t-times[0]-i*interval)>1e-6 for i,t in enumerate(times)):raise ValueError('不支持此步长或非规则时标')
        parts=path.strip().split('/')
        if len(parts)!=8 or parts[0] or parts[7] or parts[4] or not parts[3] or not path.isascii():raise ValueError('路径应为 /A/B/C//步长/F/，仅用英文字符')
        parts[5]=tag
        if version not in (6,7) or kind not in ('PER-AVER','PER-CUM','INST-VAL'):raise ValueError('记录类型或版本不支持')
        dt.datetime.strptime(start,'%Y-%m-%dT%H:%M')
        vals=values(record)
        if len(vals)!=len(rows):raise ValueError('含缺测点，禁止静默补零')
        self.publishing=True
        with tempfile.TemporaryDirectory() as t:
            f=Path(t)/'values';f.write_text('\n'.join(map(str,vals)))
            d=self.bridge('write'+str(version),file,'/'.join(parts),start,record['unit'],kind,f)
        return f"DSS{d['version']} · {len(d['values'])} 点已回读校验  {'/'.join(parts)}"
    def inspect(self,path,steady=False):
        path=Path(path)
        if not path.is_file() or path.suffix.lower() not in ('.prj','.hms'):raise ValueError('请选择 .prj 或 .hms 入口')
        with tempfile.TemporaryDirectory() as t:
            db=Path(t)/'project.db'
            self.call(HYDRO,'import',path.parent,db)
            with closing(sqlite3.connect(db)) as con:
                files=con.execute('select name,type from files order by name').fetchall()
                kind='HEC-HMS' if path.suffix.lower()=='.hms' else 'HEC-RAS'
                entries=[name for name,k in files if k==kind]
                if entries!=[path.name]:raise ValueError('请将一个完整工程单独放在同一目录，确认选择的是水利工程入口')
                meta=con.execute('select id,key,value from metadata order by id,seq').fetchall()
                links=con.execute('select src,raw,status from links order by status,src').fetchall()
            if steady:
                r=tsv(self.call(HYDRO,'steady',db))
                return group(r,'station',['profile','river','reach'],[('stage_m','M','水位'),('Q_m3s','CMS','流量')])
            return dict(path=str(path),files=files,meta=meta,links=links)
    def transfer(self,source,paths,start,end,version,dest):
        records={}
        for path in paths:
            parts=path.split('/')
            if len(parts)!=8:raise ValueError('记录路径格式错误')
            parts[4]=''
            key='/'.join(parts)
            records[key.upper()]=key
        if not records:raise ValueError('请选择规则记录')
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/'records.tsv'
            lines=[]
            for key in records.values():
                fields=['regular',str(Path(source).resolve(strict=True)),key,start,end]
                if any(set(x)&set('\t\r\n') for x in fields):raise ValueError('字段含控制字符')
                lines.append('\t'.join(fields))
            f.write_text('\n'.join(lines),'utf8')
            return json.loads(self.call(PY,ROOT/'tools/dss_convert.py',f,str(version),dest))
    def calculate(self,o):
        p=o['params'];mode=o['mode']
        if mode=='RAS 恒定流':return self.inspect(o['imports']['HEC-RAS']['path'],True)
        if mode=='降雨径流联算':return self.rain(o)
        slug=C.CASES.get(mode)
        if slug or mode==C.CUSTOM:
            model=C.parse((BUILD/'M21'/f'{slug}.in').read_text()) if slug else o.get('compound')
            if not model:raise ValueError('请先打开断面编辑器并应用模型')
            model=dict(model,steps=int(p['steps']),transition=fnum(p['transition']))
            r=tsv(self.call(BUILD/'dynamic1d.exe','box21',data=C.encode(model,fnum(p['factor']))))
        elif mode=='EX1 动态试算':text=scenario(ROOT/'fixtures/RAS/EX1/raw/EX1.g01')
        elif mode=='双支流教学':text=(ROOT/'examples/M19/demo.in').read_text()
        elif mode=='自定义河网':text=o['box']
        elif mode in ('Mixed Flow 2.0','Mixed Flow 1.9'):text=(BUILD/'M20/box.in').read_text()
        else:raise ValueError('未知计算方案')
        if not slug and mode!=C.CUSTOM:
            lines=text.splitlines();header=lines[0].split()
            if len(header)!=7:raise ValueError('需要七字段隐式河网输入')
            header[3]=str(int(p['steps']));header[6]=str(fnum(p['transition']))
            lines[0]=' '.join(header);factor=fnum(p['factor'])
            if factor<=0:raise ValueError('糙率倍率必须大于零')
            j=1
            for i in range(int(header[2])):
                n=int(lines[j].split()[1]);j+=1
                for _ in range(n):
                    cell=lines[j].split();cell[2]=str(float(cell[2])*factor);lines[j]=' '.join(cell);j+=1
            r=tsv(self.call(BUILD/'dynamic1d.exe','box20' if mode=='Mixed Flow 2.0' else 'box',data='\n'.join(lines)))
        if slug or mode.startswith('Mixed'):
            with (BUILD/(f'M21/{slug}.csv' if slug else 'M20/wave.csv')).open() as f:ref=list(csv.DictReader(f))
            if len(r)!=len(ref):raise ValueError('对标时长不匹配')
            for a,b in zip(r,ref):
                if any(a[k]!=b[k] for k in ('cell','reach','end_s')):raise ValueError('对标时标不一致')
                for key in ('stage_m','Q_m3s'):a['ras_'+key]=b['ras_'+key]
        for a in r:
            a['位置']=f"河段 {int(a['reach'])+1} / 断面 {int(a['cell'])+1}"
        return group(r,'end_s',['位置'],[('stage_m','M','水位'),('Q_m3s','CMS','流量')])
    def rain(self,o):
        p=o['params']
        def hrs(k):return str(fnum(p[k])*3600)
        with tempfile.TemporaryDirectory() as t:
            file=Path(t)/'event.dss'
            obj=json.loads(self.call(PY,ROOT/'tools/runoff_dss.py',o['dss'],p['path'],p['start'],p['end'],p['cn'],p['ratio'],p['area'],hrs('tc'),'7',file,
                '--route',hrs('storage'),hrs('k'),p['x'],p['base'],p['decay'],'--dynamic',ROOT/'examples/M19/network.json'))
            records=[]
            for r in obj['records']:
                s=self.read(file,dict(path=r['path'],start=obj['start'][:16],end=r['end'][:16]))[0]
                s['label']={'FLOW':'河网入流','STAGE':'出口水位','FLOW-OUT':'出口流量','LOSS':'损失','PRECIP-EXCESS':'净雨','DIRECT':'直接径流','BASE':'基流','INFLOW':'河道入流'}[r['path'].split('/')[3]]
                records.append(s)
            return records
