"""Local Shapefile canvas. Coordinates remain in the source CRS."""
import math,struct,tkinter as tk
from tkinter import ttk
from pathlib import Path
def load_shape(name):
    p=Path(name)
    if p.stat().st_size>64000000:raise ValueError('请使用小于 64 MB 的图层')
    side={a.suffix.lower():a for a in p.parent.iterdir() if a.stem.casefold()==p.stem.casefold()}
    raw=p.read_bytes()
    if len(raw)<100 or struct.unpack_from('>I',raw)[0]!=9994 or struct.unpack_from('>I',raw,24)[0]*2!=len(raw):raise ValueError('SHP 头或长度无效')
    kind=struct.unpack_from('<I',raw,32)[0]
    if kind not in (1,3,5):raise ValueError('仅支持二维点、线、面 Shapefile')
    bounds=struct.unpack_from('<4d',raw,36)
    features=[];i=100
    while i<len(raw):
        seq,n=struct.unpack_from('>II',raw,i);i+=8
        b=memoryview(raw)[i:i+n*2];i+=n*2
        if len(b)!=n*2 or seq!=len(features)+1:raise ValueError('SHP 记录损坏')
        t=struct.unpack_from('<I',b)[0];parts=[]
        if t and t!=kind:raise ValueError('混合类型')
        if t==1:parts=[[struct.unpack_from('<dd',b,4)]]
        elif t:
            m,k=struct.unpack_from('<II',b,36)
            if not 0<m<=k or 44+4*m+16*k!=len(b):raise ValueError('几何坐标数量无效')
            offsets=[*struct.unpack_from(f'<{m}I',b,44),k]
            pts=list(struct.iter_unpack('<dd',b[44+4*m:]))
            if offsets[0] or any(a>=z for a,z in zip(offsets,offsets[1:])):raise ValueError('分段索引无效')
            parts=[pts[a:z] for a,z in zip(offsets,offsets[1:])]
            if any(len(part)<(4 if t==5 else 2) for part in parts):raise ValueError('点数不足')
            if t==5:parts.sort(key=lambda ring:-abs(area(ring)))
        if any(not math.isfinite(v) for part in parts for xy in part for v in xy):raise ValueError('坐标无效')
        features.append(parts)
    attrs=[];fields=[]
    enc=side['.cpg'].read_text().strip() if '.cpg' in side else 'gb18030'
    if enc.isdigit():enc='cp'+enc
    if '.dbf' in side:
        b=side['.dbf'].read_bytes()
        count,head,size=struct.unpack_from('<IHH',b,4)
        if count!=len(features) or head+size*count>len(b):raise ValueError('DBF 与几何记录不匹配')
        for i in range(32,head-1,32):
            if b[i]==13:break
            fields.append((b[i:i+11].split(b'\0')[0].decode(enc,'replace'),b[i+16]))
        if sum(w for _,w in fields)+1>size:raise ValueError('DBF 字段越界')
        for i in range(count):
            at=head+i*size+1;row={}
            for key,w in fields:
                row[key]=b[at:at+w].decode(enc,'replace').strip();at+=w
            attrs.append(row)
    return dict(name=p.name,features=features,kind=kind,bounds=bounds,attrs=attrs,encoding=enc,crs=side['.prj'].read_text(errors='replace') if '.prj' in side else '')
def area(ring):return sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(ring,ring[1:]))
class Map(ttk.Frame):
    def __init__(self,parent):
        super().__init__(parent)
        self.layer=None;self.active=None
        self.info=tk.StringVar(value='导入 Shapefile 后可拖动、滚轮缩放、单击查看属性')
        ttk.Label(self,textvariable=self.info).pack(anchor='w',pady=6)
        tools=ttk.Frame(self);tools.pack(fill='x')
        self.search=tk.StringVar()
        field=ttk.Entry(tools,textvariable=self.search,width=24);field.pack(side='left')
        field.bind('<Return>',lambda e:self.locate())
        ttk.Button(tools,text='按属性定位下一项',command=self.locate).pack(side='left')
        ttk.Button(tools,text='全图',command=self.fit).pack(side='left')
        self.coord=tk.StringVar();ttk.Label(tools,textvariable=self.coord).pack(side='right')
        self.transform=None
        self.text=tk.Text(self,width=26,relief='flat',font=('Microsoft YaHei UI',10),padx=10,pady=10)
        self.text.pack(side='right',fill='y')
        self.c=c=tk.Canvas(self,bg='#e5eef3',highlightthickness=0);c.pack(fill='both',expand=True)
        c.bind('<Configure>',lambda e:self.fit())
        c.bind('<MouseWheel>',lambda e:self.zoom(e.x,e.y,1.3 if e.delta>0 else 1/1.3))
        c.bind('<Button-1>',self.press);c.bind('<B1-Motion>',self.move)
        c.bind('<Motion>',self.position)
    def position(self,e):
        if self.layer and self.transform:
            a,b,k=self.transform
            self.coord.set(f'原始坐标  X {(e.x-a)/k:.5f}   Y {(b-e.y)/k:.5f}')
    def locate(self):
        term=self.search.get().strip().casefold()
        if not term or not self.layer:return
        attrs=self.layer['attrs'] or []
        start=int(self.active[1:])+1 if self.active else 0
        for offset in range(len(attrs)):
            i=(offset+start)%len(attrs)
            if not any(term in str(v).casefold() for v in attrs[i].values()):continue
            self.fit();tag='f'+str(i);box=self.c.bbox(tag)
            if not box:continue
            a,b,x,y=box;w,h=self.c.winfo_width(),self.c.winfo_height()
            self.shift((w-a-x)/2,(h-b-y)/2)
            self.zoom(w/2,h/2,min(40,.8*w/max(1,x-a),.8*h/max(1,y-b)))
            self.select_feature(tag);return
        self.coord.set('未找到匹配属性')
    def press(self,e):
        self.xy=(e.x,e.y)
        tags=self.c.gettags('current')
        if self.layer and tags and tags[0].startswith('f'):
            self.select_feature(tags[0])
    def select_feature(self,tag):
            i=int(tag[1:])
            if self.active:self.c.itemconfigure(self.active,width=1)
            self.active=tag;self.c.itemconfigure(tag,width=3)
            attrs=self.layer['attrs']
            self.text.delete('1.0','end');self.text.insert('end',f'要素 {i+1}\n\n'+'\n'.join(f'{k}   {v}' for k,v in (attrs[i] if attrs else {}).items()))
    def move(self,e):
        self.shift(e.x-self.xy[0],e.y-self.xy[1]);self.xy=e.x,e.y
    def shift(self,x,y):
        if not self.transform:return
        a,b,k=self.transform;self.transform=a+x,b+y,k
        self.c.move('all',x,y)
    def zoom(self,x,y,f):
        if not self.transform:return
        a,b,k=self.transform
        if not 1e-20<k*f<1e20:return
        self.transform=x+(a-x)*f,y+(b-y)*f,k*f
        self.c.scale('all',x,y,f,f)
    def show(self,layer):
        self.coord.set('');self.transform=None
        self.layer=layer;self.active=None;self.text.delete('1.0','end')
        if not layer:self.c.delete('all');self.info.set('尚未加载图层');return
        self.info.set(f"{layer['name']}   ·   {len(layer['features'])} 个要素   ·   "+('原始坐标' if layer['crs'] else '坐标系未知')+'   ·   单击查属性')
        self.text.insert('end','属性编码  '+layer['encoding']+'\n\n'+(layer['crs'] or '没有坐标系文件'))
        self.fit()
    def fit(self):
        if not self.layer:return
        c=self.c;c.delete('all');w,h=c.winfo_width(),c.winfo_height()
        if min(w,h)<10:return
        a,b,x,y=self.layer['bounds'];k=min((w-10)/max(x-a,1e-9),(h-10)/max(y-b,1e-9))
        self.transform=w/2-(a+x)*k/2,h/2+(b+y)*k/2,k
        for i,parts in enumerate(self.layer['features']):
            for ring in parts:
                pts=[(w/2+(u-(a+x)/2)*k,h/2-(v-(b+y)/2)*k) for u,v in ring]
                tag='f'+str(i)
                if self.layer['kind']==1:
                    u,v=pts[0];c.create_oval(u-3,v-3,u+3,v+3,fill='#e28a33',tags=tag)
                elif self.layer['kind']==3:c.create_line(*pts,fill='#137a90',width=2,tags=tag)
                else:c.create_polygon(*pts,fill=('#b3dace','#94cabc','#cce4dc')[i%3] if area(ring)<0 else '#e5eef3',outline='#467c7c',tags=tag)
def schematic(path):
    """Read layout coordinates only. Never assume these are projected map coordinates."""
    p=Path(path)
    try:s=p.read_text('utf-8-sig')
    except UnicodeDecodeError:s=p.read_text('gb18030',errors='replace')
    features=[];attrs=[];kind=3
    if p.suffix.lower()=='.basin':
        kind=1;name='';props={}
        for line in s.splitlines():
            key,_,v=line.strip().partition(':');v=v.strip()
            if key in ('Junction','Reservoir','Subbasin','Source','Sink','Diversion','Reach'):
                name=v;props={'名称':v,'类型':key}
            elif name and key=='End':
                if 'Canvas X' in props and 'Canvas Y' in props:
                    features.append([[(float(props['Canvas X']),float(props['Canvas Y']))]]);attrs.append(props)
                name=''
            elif name and key in ('Canvas X','Canvas Y','Area','Downstream','Transform'):props[key]=v
    else:
        lines=s.splitlines();reach='';station=''
        for j,line in enumerate(lines):
            key,_,value=line.partition('=')
            if key=='River Reach':reach=value.strip()
            if key=='Type RM Length L Ch R ':station=value.split(',')[1].strip()
            if key in ('Reach XY','XS GIS Cut Line'):
                n=int(value)
                if not 2<=n<=500000:continue
                points=[]
                for row in lines[j+1:j+1+(n+1)//2]:
                    for i in range(0,len(row.rstrip()),32):
                        points.append((float(row[i:i+16]),float(row[i+16:i+32])))
                if len(points)!=n:raise ValueError('河段坐标记录不完整')
                features.append([points]);attrs.append({'河段':reach,'类型':key,'桩号':station if key!='Reach XY' else ''})
    if not features:raise ValueError('文件没有支持的平面坐标')
    xy=[pt for parts in features for part in parts for pt in part]
    x,y=zip(*xy)
    if not all(map(math.isfinite,x+y)):raise ValueError('非法坐标')
    return dict(name=p.name+' · 示意图',features=features,attrs=attrs,kind=kind,
                bounds=[min(x),min(y),max(x),max(y)],encoding='工程文本',crs='模型布局坐标，未经地理配准')
