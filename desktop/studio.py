"""HydroCampus 2.0 – Tk desktop application."""
import copy,csv,datetime as dt,math,queue,threading,sys
from pathlib import Path
import tkinter as tk
from tkinter import ttk,filedialog as fd,messagebox as mb,simpledialog
import engine as E
from mapview import Map,load_shape,schematic
NAV='#112f42';TEAL='#087c73';BG='#f0f4f6';TEXT='#153748'
FONT='Microsoft YaHei UI'
import compound as C,editor
MODES=[*C.CASES,C.CUSTOM,'双支流教学','EX1 动态试算','Mixed Flow 2.0','Mixed Flow 1.9','自定义河网','RAS 恒定流','降雨径流联算']
RAINFILE=E.ROOT/'fixtures/DSS/sample7/raw/sample7.dss'
def btn(parent,label,cmd,primary=False):
    b=ttk.Button(parent,text=label,command=cmd,style='Primary.TButton' if primary else 'TButton')
    b.pack(side='left',padx=(0,7),pady=4);return b
def row(parent):
    f=ttk.Frame(parent);f.pack(fill='x',pady=3);return f
def note(parent,text):
    x=ttk.Label(parent,text=text,foreground='#486475',wraplength=790);x.pack(anchor='w',pady=6);return x
def select(p,var,width=28):
    b=ttk.Combobox(p,textvariable=var,width=width,state='readonly')
    b.pack(side='left',padx=(0,9),pady=4);return b
def table(parent,fields,height=9):
    f=ttk.Frame(parent);f.pack(fill='both',expand=True,pady=5)
    t=ttk.Treeview(f,columns=list(range(len(fields))),show='headings',height=height)
    for j,(name,w) in enumerate(fields):
        t.heading(j,text=name);t.column(j,width=w,minwidth=60)
    for orient,side,fill in [('vertical','right','y'),('horizontal','bottom','x')]:
        bar=ttk.Scrollbar(f,orient=orient,command=t.yview if side=='right' else t.xview)
        bar.pack(side=side,fill=fill);t.configure(**{fill+'scrollcommand':bar.set})
    t.pack(fill='both',expand=True);return t
def reset(t,rows):
    t.delete(*t.get_children())
    for r in rows:t.insert('','end',values=r)
class Studio(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title('水利工程一体化计算平台  2.1');self.geometry(f'{min(1220,self.winfo_screenwidth()-40)}x{min(800,self.winfo_screenheight()-90)}');self.minsize(980,640)
        self.option_add('*Font','{Microsoft YaHei UI} 10')
        style=ttk.Style();style.theme_use('clam')
        style.configure('.',font=(FONT,10),foreground=TEXT,background=BG)
        style.configure('TButton',padding=(11,7),background='white',borderwidth=0)
        style.map('TButton',background=[('active','#d5e8ed')])
        style.configure('Primary.TButton',background=TEAL,foreground='white')
        style.map('Primary.TButton',background=[('active','#075d58')])
        style.configure('Treeview',background='white',fieldbackground='white',rowheight=27)
        style.configure('Treeview.Heading',background='#dfe9ee',padding=6)
        style.map('Treeview',background=[('selected','#196f7e')],foreground=[('selected','white')])
        style.configure('TEntry',padding=5);style.configure('TCombobox',padding=5)
        self.job=None;self.events=queue.Queue();self.current=None;self.dirty=False;self.active=None
        self.params={k:tk.StringVar(value=v) for k,v in E.DEFAULTS.items()}
        self.mode=tk.StringVar();self.status=tk.StringVar(value='就绪');self.titlevar=tk.StringVar()
        self.kind=tk.StringVar();self.layer=tk.StringVar();self.runname=tk.StringVar();self.channel=tk.StringVar()
        import tkinter.font as tkfont
        rail_width=max(180,tkfont.Font(family=FONT,size=16,weight='bold').measure('水利工程平台')+42)
        rail=tk.Frame(self,bg=NAV,width=rail_width);rail.pack(side='left',fill='y');rail.pack_propagate(False)
        tk.Label(rail,text='水利工程平台',font=(FONT,16,'bold'),fg='white',bg=NAV).pack(anchor='w',padx=18,pady=(26,4))
        tk.Label(rail,text='HYDRO CAMPUS    2.1',font=('Segoe UI',9,'bold'),fg='#85d5cc',bg=NAV).pack(anchor='w',padx=19,pady=(0,32))
        body=ttk.Frame(self,padding=(20,12));body.pack(fill='both',expand=True)
        head=row(body)
        ttk.Label(head,textvariable=self.titlevar,font=(FONT,15,'bold'),width=17).pack(side='left')
        for s,fn in [('新建',self.new),('打开',self.open),('保存',self.save),('另存为',lambda:self.save(True))]:btn(head,s,fn)
        btn(head,'运行计算',self.solve,True)
        foot=ttk.Frame(body);foot.pack(side='bottom',fill='x')
        self.bar=ttk.Progressbar(foot,mode='indeterminate',length=110);self.bar.pack(side='right')
        ttk.Button(foot,text='取消任务',command=self.cancel).pack(side='right',padx=6)
        ttk.Label(foot,textvariable=self.status).pack(side='left',fill='x',expand=True)
        self.pages=[];self.nav=[];self.fitted=set()
        for i,(name,init) in enumerate([('工程管理',self.projects),('GIS 地图',self.maps),('DSS 数据',self.dss),('模型与参数',self.models),('成果分析',self.analysis)]):
            frame=ttk.Frame(body);self.pages.append(frame)
            b=tk.Button(rail,text=f'  {i+1:02}    {name}',anchor='w',relief='flat',bd=0,pady=14,fg='white',bg=NAV,activebackground='#22546b',activeforeground='white',command=lambda j=i:self.page(j))
            b.pack(fill='x');self.nav.append(b)
            ttk.Label(frame,text=name,font=(FONT,19,'bold')).pack(anchor='w',pady=(14,8))
            init(frame)
        tk.Label(rail,text='本地计算  ·  SI 单位\n教学与研究验证',justify='left',fg='#b0cbd5',bg=NAV).pack(side='bottom',anchor='w',padx=18,pady=25)
        self.install(E.project('未命名工程'))
        self.protocol('WM_DELETE_WINDOW',self.close)
        self.after(80,self.poll)
        for v in self.params.values():v.trace_add('write',self.changed)
        self.bind('<Control-s>',lambda _:self.save());self.bind('<Control-o>',lambda _:self.open())
    def changed(self,*_):
        self.dirty=True;self.titlevar.set(self.obj['name']+'  *')
    def page(self,i):
        for n,f in enumerate(self.pages):
            f.pack_forget();self.nav[n].configure(bg=TEAL if n==i else NAV)
        self.pages[i].pack(fill='both',expand=True)
        if i not in self.fitted:
            self.fitted.add(i)
            self.after_idle(self.fit_page)
    def fit_page(self):
        self.update_idletasks()
        w=min(self.winfo_screenwidth()-28,max(self.winfo_width(),self.winfo_reqwidth()+12,self.minsize()[0]))
        h=min(self.winfo_screenheight()-88,max(self.winfo_height(),self.winfo_reqheight()+10,self.minsize()[1]))
        if w>self.winfo_width()+3 or h>self.winfo_height()+3:
            self.geometry(f'{w}x{h}+{max(0,(self.winfo_screenwidth()-w)//2)}+{max(0,(self.winfo_screenheight()-h)//2-30)}')
    def idle(self):
        if self.job:self.status.set('任务运行中，请先等待完成或取消');return False
        return True
    def guard(self):
        if not self.idle():return False
        if not self.dirty:return True
        r=mb.askyesnocancel('未保存的更改','先保存当前工程吗？')
        return r is not None and (not r or self.save())
    def close(self):
        if self.job:self.cancel();self.status.set('正在取消，请稍后关闭');return
        if self.guard():self.destroy()
    def new(self):
        if self.guard():
            s=simpledialog.askstring('新建工程','工程名称')
            if s and s.strip():self.install(E.project(s.strip()))
    def open(self):
        if not self.guard():return
        name=fd.askopenfilename(filetypes=[('水利工程','*.hcamp')])
        if name:self.install(E.open_project(name),Path(name))
    def sync(self):
        self.obj['params']={k:v.get().strip() for k,v in self.params.items()};self.obj['mode']=self.mode.get()
        return self.obj
    def save(self,other=False):
        if not self.idle():return False
        target=self.current if not other else None
        if not target:
            new=fd.asksaveasfilename(defaultextension='.hcamp',initialfile=self.obj['name']+'.hcamp',filetypes=[('水利工程','*.hcamp')],confirmoverwrite=False)
            if not new:return False
            target=Path(new)
        E.save(target,self.sync(),target!=self.current)
        self.current=target;self.dirty=False;self.titlevar.set(self.obj['name']);self.status.set('已保存  '+str(target));return True
    def install(self,o,path=None):
        self.obj=o;self.current=path;self.mode.set(o['mode']);self.active=None
        for k,v in self.params.items():v.set(o['params'][k])
        self.paths=[];self.dfile.configure(text=o['dss'] or '未选择文件');self.catalog.delete(0,'end')
        self.refresh_imports();self.refresh_layers();self.refresh_runs();self.model_hint()
        self.dirty=False;self.titlevar.set(o['name']);self.page(0)
        self.status.set('当前方案  ·  '+o['mode']+'    运行计算可直接试算')
    def report_callback_exception(self,kind,error,tb):
        self.status.set('操作未完成');mb.showerror('请检查输入',str(error))
    def task(self,title,fn,done):
        if not self.idle():return
        self.job=job=E.Job();self.status.set(title+'…');self.bar.start()
        def worker():
            try:self.events.put((done,fn(job),None))
            except Exception as exc:self.events.put((done,None,exc))
        threading.Thread(target=worker,daemon=True).start()
    def cancel(self):
        if self.job and not getattr(self.job,'publishing',False):self.job.cancel()
        elif self.job:self.status.set('正在校验并发布，完成后请检查新文件')
    def poll(self):
        self.after(80,self.poll)
        try:done,data,err=self.events.get_nowait()
        except queue.Empty:return
        cancelled=self.job.cancelled.is_set();self.job=None;self.bar.stop()
        if cancelled:self.status.set('任务已取消，原成果保留');return
        if err:raise err
        self.status.set('操作完成');done(data)
    def projects(self,p):
        note(p,'先选工程入口，或直接试算内置案例。导入会扫描入口所在目录，请将每个工程放在独立文件夹。')
        f=row(p)
        btn(f,'导入 HEC-HMS',lambda:self.import_file('hms'),True);btn(f,'导入 HEC-RAS',lambda:self.import_file('prj'),True)
        btn(f,'示例 · Tifton',lambda:self.inspect(E.ROOT/'fixtures/HMS/H-001/raw/Tifton_Group12.hms'))
        btn(f,'示例 · EX1',lambda:self.inspect(E.ROOT/'fixtures/RAS/EX1/raw/EX1.prj'))
        f=row(p);self.sources=select(f,self.kind,17);self.sources.bind('<<ComboboxSelected>>',lambda _:self.refresh_imports())
        self.basin=tk.StringVar();self.basins=select(f,self.basin,29)
        btn(f,'采用子流域参数',self.adopt);btn(f,'工程示意图',self.layout_map)
        self.summary=note(p,'')
        self.index=table(p,[('来源文件',220),('分类 / 字段',230),('内容 / 引用状态',350)])
        note(p,'工程文件保存索引、参数、地图和成果快照。重新计算仍需对应的外部原件。HMS 参数映射不包含 SMA 连续模拟。')
    def import_file(self,suffix):
        name=fd.askopenfilename(filetypes=[('工程入口','*.'+suffix)])
        if name:self.inspect(Path(name))
    def inspect(self,path):
        kind='HEC-HMS' if path.suffix.lower()=='.hms' else 'HEC-RAS'
        def done(data):
            self.obj['imports'][kind]=data;self.kind.set(kind);self.changed();self.refresh_imports()
            if kind=='HEC-RAS':self.mode.set('RAS 恒定流');self.model_hint()
        self.task('建立工程索引',lambda j:j.inspect(path),done)
    def refresh_imports(self):
        imports=self.obj['imports'];self.sources['values']=list(imports)
        if self.kind.get() not in imports:self.kind.set(next(iter(imports),''))
        data=imports.get(self.kind.get());self.basin.set('');self.basins['values']=[];self.groups={}
        if not data:
            self.summary.configure(text='尚未导入工程   ·   可直接在「模型与参数」选择双支流或 Mixed Flow')
            reset(self.index,[]);return
        bad=[r for r in data['links'] if r[-1]!='ok']
        self.summary.configure(text=f"{data['path']}\n{len(data['files'])} 个文件    {len(data['links'])} 项引用    {len(bad)} 项需核查")
        rows=[(s,'引用 · '+status,v) for s,v,status in bad]+[(s,'文件',typ) for s,typ in data['files']]+data['meta']
        reset(self.index,rows)
        units={};active={}
        for file,key,value in data['meta']:
            if key=='basin.unit system':units[file]=value
            if key=='basin.subbasin':
                active[file]=file+' / '+value;self.groups[active[file]]={'unit':units.get(file)}
            if file in active:self.groups[active[file]][key]=value
        self.basins['values']=list(self.groups)
        if self.groups:self.basins.current(0)
    def adopt(self):
        if not self.basin.get():raise ValueError('先导入 HMS 并选择子流域')
        d=self.groups[self.basin.get()]
        if d['unit'] not in ('English','Metric'):raise ValueError('未知面积单位')
        mapped={'area':float(d['basin.area'])*(2.589988110336 if d['unit']=='English' else 1)}
        for key,field in [('tc','time of concentration'),('storage','storage coefficient'),('cn','curve number')]:
            if 'basin.'+field in d:mapped[key]=float(d['basin.'+field])
        if not mb.askokcancel('核对参数','仅采用下列字段。其余参数保持当前方案，需自行核对。\n'+str(mapped)+'\n不复现原工程 SMA 或地下水模型。'):return
        for k,v in mapped.items():self.params[k].set(f'{v:.10g}')
        self.mode.set('降雨径流联算');self.model_hint();self.page(3)
    def layout_map(self):
        kind=self.kind.get()
        if not kind:raise ValueError('请先导入工程')
        data=self.obj['imports'][kind]
        folder=Path(data['path']).parent
        if kind=='HEC-HMS':
            if not self.basin.get():raise ValueError('没有可用子流域')
            fid=self.basin.get().split(' / ')[0]
            path=folder/next(n for n,_ in data['files'] if n.lower()==fid)
        else:
            files=[n for n,t in data['files'] if t=='RAS-geometry']
            if len(files)!=1:
                s=fd.askopenfilename(initialdir=folder,filetypes=[('河道几何','*.g??')])
                if not s:return
                path=Path(s)
            else:path=folder/files[0]
        if not path.resolve().is_relative_to(folder.resolve()):raise ValueError('请选择工程目录中的文件')
        def done(layer):
            self.obj['layers'].append(layer);self.changed();self.refresh_layers();self.page(1)
        self.task('读取工程示意坐标',lambda _:schematic(path),done)
    def maps(self,p):
        f=row(p)
        btn(f,'添加图层',self.pick_map,True);btn(f,'世界边界示例',lambda:self.add_map(next((E.ROOT/'fixtures/GIS/world/raw').glob('*.shp'))))
        self.layers=select(f,self.layer,26);self.layers.bind('<<ComboboxSelected>>',lambda _:self.map.show(self.obj['layers'][self.layers.current()]))
        btn(f,'全图',lambda:self.map.fit());btn(f,'移除',self.remove_layer)
        self.map=Map(p);self.map.pack(fill='both',expand=True)
    def pick_map(self):
        path=fd.askopenfilename(filetypes=[('二维点、线或面','*.shp')])
        if path:self.add_map(path)
    def add_map(self,path):
        def done(layer):
            self.obj['layers'].append(layer);self.changed();self.refresh_layers()
        self.task('读取几何与属性',lambda _:load_shape(path),done)
    def remove_layer(self):
        if self.obj['layers']:self.obj['layers'].pop(self.layers.current());self.refresh_layers();self.changed()
    def refresh_layers(self):
        a=self.obj['layers'];self.layers['values']=[f"{i+1}  {l['name']}" for i,l in enumerate(a)]
        self.layer.set('')
        if a:self.layers.current(len(a)-1)
        self.map.show(a[-1] if a else None)
    def field(self,p,k,label,width=14):
        ttk.Label(p,text=label).pack(side='left',padx=(0,5))
        e=ttk.Entry(p,textvariable=self.params[k],width=width);e.pack(side='left',padx=(0,16));return e
    def dss(self,p):
        f=row(p);btn(f,'打开 DSS6 / DSS7',self.open_dss,True);btn(f,'Green River 示例',lambda:self.catalogue(RAINFILE,True))
        btn(f,'重载目录',lambda:self.catalogue(self.obj['dss']));btn(f,'录入序列',self.manual)
        for v in (6,7):btn(f,f'多选转 DSS{v}',lambda v=v:self.transfer(v))
        self.dfile=note(p,'')
        f=row(p);self.field(f,'path','记录路径',60)
        f=row(p);self.field(f,'start','起点',19);self.field(f,'end','终点',19)
        btn(f,'读取并分析',self.read,True);btn(f,'作为降雨输入',self.use_rain)
        note(p,'选择记录后填写时间，格式为 1992-04-22T01:00。只读规则序列，双击目录项可填入去日期块的路径。')
        f=row(p);self.query=tk.StringVar();self.paths=[]
        ttk.Label(f,text='过滤目录   ').pack(side='left');ttk.Entry(f,textvariable=self.query,width=40).pack(side='left')
        self.query.trace_add('write',lambda *_:self.filter_paths())
        frame=ttk.Frame(p);frame.pack(fill='both',expand=True,pady=6)
        self.catalog=tk.Listbox(frame,selectmode="extended",exportselection=False,relief='flat',font=('Consolas',11),selectbackground=TEAL)
        for orient,side,fill in [('vertical','right','y'),('horizontal','bottom','x')]:
            bar=ttk.Scrollbar(frame,orient=orient,command=self.catalog.yview if side=='right' else self.catalog.xview)
            bar.pack(side=side,fill=fill);self.catalog.configure(**{fill+'scrollcommand':bar.set})
        self.catalog.pack(fill='both',expand=True)
        self.catalog.bind('<<ListboxSelect>>',self.choose_path)
    def transfer(self,v):
        paths=[self.catalog.get(i) for i in self.catalog.curselection()]
        if not paths:raise ValueError('请用 Ctrl 或 Shift 选择规则序列，按填写的时间窗转换')
        dest=fd.asksaveasfilename(defaultextension='.dss',title='新建 DSS 文件，目标不能已存在')
        if dest:
            args=(self.obj['dss'],paths,self.params['start'].get(),self.params['end'].get(),v,dest)
            self.task('转换并回读核对',lambda j:j.transfer(*args),lambda d:mb.showinfo('完成',f"已核对 {len(d['records'])} 条序列"))
    def manual(self):
        win=tk.Toplevel(self);win.title('录入规则时间序列');win.transient(self);win.grab_set()
        box=ttk.Frame(win,padding=20);box.pack()
        f=row(box);unit=tk.StringVar(value='CMS');kind=tk.StringVar(value='PER-AVER')
        select(f,unit,10)['values']=['CMS','M','MM','INCHES','CFS','FT']
        select(f,kind,14)['values']=['INST-VAL','PER-AVER','PER-CUM']
        start=tk.StringVar(value=self.params['start'].get());minutes=tk.StringVar(value='60')
        f=row(box);ttk.Label(f,text='首值时刻  ').pack(side='left')
        ttk.Entry(f,textvariable=start,width=19).pack(side='left')
        ttk.Label(f,text='   间隔（分钟）  ').pack(side='left')
        select(f,minutes,6)['values']=['1','5','10','15','30','60','360','1440']
        note(box,'从 Excel 粘贴单列数值。预览后可在成果页写出 DSS6 或 DSS7。')
        text=tk.Text(box,width=58,height=12);text.pack()
        def accept():
            t=dt.datetime.strptime(start.get(),'%Y-%m-%dT%H:%M')
            step=int(minutes.get());vals=text.get('1.0','end').split()
            if not 2<=len(vals)<=100000:raise ValueError('需要 2 至 100000 个值')
            rows=[dict(end_s=i*step*60,value=E.fnum(v)) for i,v in enumerate(vals)]
            item=E.series(rows,'end_s','value',unit.get(),'手动录入',kind=kind.get(),minutes=step,start=t.isoformat())
            win.destroy();self.record('手动录入',self.sync(),[item])
        btn(row(box),'预览并加入成果',accept,True)
    def filter_paths(self):
        self.catalog.delete(0,'end')
        for path in self.paths:
            if self.query.get().lower() in path.lower():self.catalog.insert('end',path)
    def choose_path(self,*_):
        if self.catalog.curselection():
            parts=self.catalog.get(self.catalog.curselection()[0]).split('/')
            if len(parts)==8:
                parts[4]='';self.params['path'].set('/'.join(parts))
    def open_dss(self):
        name=fd.askopenfilename(filetypes=[('HEC-DSS','*.dss')])
        if name:self.catalogue(name)
    def catalogue(self,name,example=False):
        if not name:raise ValueError('请先选择 DSS 文件')
        def done(d):
            self.obj['dss']=str(name);self.paths=d['records'];self.query.set('')
            self.dfile.configure(text=f"DSS{d['version']}   ·   {len(self.paths)} 条目录记录   ·   {name}")
            if example:
                for k in ('start','end','path'):self.params[k].set(E.DEFAULTS[k])
            self.changed()
        self.task('读取 DSS 目录',lambda j:j.bridge('catalog',name),done)
    def read(self):
        obj=copy.deepcopy({k:v for k,v in self.sync().items() if k in ('params','dss')})
        if not obj['dss']:raise ValueError('请先打开 DSS 文件')
        self.task('读取规则序列',lambda j:j.read(obj['dss'],obj['params']),lambda data:self.record('DSS 读取',obj,data))
    def use_rain(self):
        self.mode.set('降雨径流联算');self.changed();self.model_hint();self.page(3)
    def models(self,p):
        f=row(p);self.chooser=select(f,self.mode,24);self.chooser['values']=MODES
        self.chooser.bind('<<ComboboxSelected>>',lambda _:self.set_mode())
        btn(f,'断面与边界编辑',lambda:editor.open_model(self),True);btn(f,'导入河网 .in',self.input_box);btn(f,'恢复默认参数',self.defaults)
        self.hint=note(p,'')
        ttk.Separator(p).pack(fill='x',pady=9)
        ttk.Label(p,text='水动力  /  隐式河网',font=(FONT,12,'bold')).pack(anchor='w')
        f=row(p);self.field(f,'steps','每时段子步数',8);self.field(f,'factor','糙率倍率',9);self.field(f,'transition','惯性过渡参数',8)
        note(p,'动态河网使用湿床联立求解。倍率只改变本次动态输入。RAS 恒定流使用导入工程原参数。')
        ttk.Separator(p).pack(fill='x',pady=8)
        ttk.Label(p,text='降雨径流  /  SCS-CN → Clark → Muskingum → 三河段河网',font=(FONT,12,'bold')).pack(anchor='w')
        for fields in [[('area','面积 km²'),('cn','曲线数 CN'),('ratio','初损比')],[('tc','汇流时间 h'),('storage','蓄水系数 h'),('k','河道 K h')],[('x','权重 X'),('base','基流 m³/s'),('decay','日退水系数')]]:
            f=row(p)
            for k,label in fields:self.field(f,k,label,10)
        note(p,'联算采用 DSS 页的时段累计降雨及示例三河段网，子步和糙率由网络文件定义。请核对单位和参数来源。')
        f=row(p);btn(f,'选择降雨记录',lambda:self.page(2));btn(f,'运行当前方案',self.solve,True)
    def model_hint(self):
        self.hint.configure(text={**dict.fromkeys(C.CASES,'177 断面 · 堤外地面按堤顶简化，越测线用端墙封闭。编辑后另存为自定义方案。'),C.CUSTOM:'请在断面与边界编辑器核对几何、分区和边界。应用后随工程保存。','双支流教学':'人工双峰入流、梯形断面与动态尾水。','EX1 动态试算':'EX1 真实几何，人工边界，统一糙率 0.04。','RAS 恒定流':'使用已导入目录中的受支持恒定流工况，按桩号展示纵剖面。','降雨径流联算':'仅适用于完整规则增量降雨，不等同于运行整个 HMS 工程。','自定义河网':'使用已载入的 box 七字段输入。'}.get(self.mode.get(),'Mixed Flow 原版首帧初始化，95 个时段。此工程参与参数选择，仅用于开发对标。'))
    def set_mode(self):
        self.changed();self.model_hint()
        self.params['steps'].set('120' if self.mode.get().startswith('Mixed') else '6')
        self.params['transition'].set('1.3' if self.mode.get()=='Mixed Flow 1.9' else '1.32')
        if self.mode.get() in C.CASES:self.params['steps'].set('30')
        if self.mode.get()==C.CUSTOM and self.obj.get('compound'):
            for k in ('steps','transition'):self.params[k].set(str(self.obj['compound'][k]))
        if self.mode.get()=='自定义河网' and self.obj.get('box'):
            a=self.obj['box'].splitlines()[0].split();self.params['steps'].set(a[3]);self.params['transition'].set(a[6])
    def defaults(self):
        for k in E.DEFAULTS:
            if k not in ('path','start','end'):self.params[k].set(E.DEFAULTS[k])
        self.set_mode()
    def input_box(self):
        name=fd.askopenfilename(filetypes=[('box 七字段','*.in')])
        if name:
            s=Path(name).read_text('utf-8-sig')
            if len(s.splitlines()[0].split())!=7:raise ValueError('河网输入格式错误')
            self.obj['box']=s;self.mode.set('自定义河网');self.set_mode()
    def solve(self):
        if not self.idle():return
        o=self.sync()
        if o['mode']=='RAS 恒定流' and 'HEC-RAS' not in o['imports']:raise ValueError('请先导入 RAS 工程')
        if o['mode']=='降雨径流联算' and not o['dss']:raise ValueError('请先在 DSS 数据页选择降雨')
        if o['mode']=='自定义河网' and not o.get('box'):raise ValueError('请导入河网 .in')
        obj=copy.deepcopy({k:v for k,v in o.items() if k not in ('runs','layers')})
        self.task('正在计算 '+o['mode'],lambda j:j.calculate(obj),lambda result:self.record(obj['mode'],obj,result))
    def record(self,name,o,data):
        if not data:raise ValueError('没有可用记录')
        run=dict(name=name+'  '+dt.datetime.now().strftime('%H:%M:%S'),params=o['params'].copy(),data=data,dss=o['dss'])
        self.obj['runs'].append(run);self.changed();self.page(4);self.refresh_runs()
        self.status.set(f"已完成    {run['name']}    {len(data)} 条成果序列")
    def analysis(self,p):
        f=row(p);self.runs=select(f,self.runname,24);self.runs.bind('<<ComboboxSelected>>',lambda _:self.channels())
        self.channelsbox=select(f,self.channel,32);self.channelsbox.bind('<<ComboboxSelected>>',lambda _:self.show())
        btn(f,'移除本次',self.remove_run)
        self.stats=note(p,'')
        self.canvas=tk.Canvas(p,height=210,bg='white',highlightthickness=0);self.canvas.pack(fill='both',expand=True)
        self.canvas.bind('<Configure>',lambda _:self.plot())
        f=row(p);btn(f,'导出当前 CSV',self.export);btn(f,'写出 DSS6 / 7',self.write,True);btn(f,'查看参数',self.details);btn(f,'纵剖面',self.profile)
        self.result=table(p,[('时刻 / 桩号',170),('平台值',170),('HEC-RAS',150),('差值',140),('水量残差 m³',150)],6)
    def profile(self):
        if not self.active or 'cell' not in self.active['rows'][0]:raise ValueError('请先选择动态河网成果')
        original=self.active
        data=self.obj['runs'][self.runs.current()]['data']
        reach=original['rows'][0]['reach']
        series=[s for s in data if s['y']==original['y'] and s['rows'][0]['reach']==reach]
        win=tk.Toplevel(self);win.title('河段纵剖面  ·  横轴为断面序号');win.geometry('810x410')
        canvas=tk.Canvas(win,bg='white');canvas.pack(expand=True,fill='both')
        label=ttk.Label(win);label.pack()
        def update(value):
            i=int(float(value));rows=[dict(s['rows'][i],number=j+1) for j,s in enumerate(series)]
            label.configure(text=f"第 {i+1} 时段     {float(rows[0]['end_s'])/3600:.4g} h     {original['label']}")
            self.draw_chart(canvas,dict(original,x='number',rows=rows))
        scale=tk.Scale(win,orient='horizontal',from_=0,to=len(original['rows'])-1,command=update)
        scale.pack(fill='x');canvas.bind('<Configure>',lambda e:update(scale.get()))
    def details(self):
        if self.active:
            r=self.obj['runs'][self.runs.current()]
            mb.showinfo(r['name'],'\n'.join(f'{k}    {v}' for k,v in r['params'].items())+'\n'+r['dss'])
    def remove_run(self):
        if self.active and mb.askyesno('移除成果','移除本次运行全部序列？'):
            self.obj['runs'].pop(self.runs.current());self.refresh_runs();self.changed()
    def refresh_runs(self):
        a=self.obj['runs'];self.runs['values']=[f"{i+1}   {r['name']}" for i,r in enumerate(a)]
        self.runname.set('')
        if a:self.runs.current(len(a)-1)
        self.channels()
    def channels(self):
        i=self.runs.current();self.channel.set('')
        a=self.obj['runs'][i]['data'] if i>=0 else []
        self.channelsbox['values']=[r['label'] for r in a]
        if a:
            title=self.obj['runs'][i]['name']
            self.channelsbox.current(148 if title.startswith("177 ") else 20 if title.startswith('Mixed Flow 2.0') else 224 if title.startswith('Mixed Flow 1.9') else 0)
        self.show()
    def show(self):
        i,j=self.runs.current(),self.channelsbox.current()
        self.active=self.obj['runs'][i]['data'][j] if i>=0 and j>=0 else None
        r=self.active;self.plot()
        if not r:
            reset(self.result,[]);self.stats.configure(text='运行计算或读取 DSS 后，在此浏览和导出成果。');return
        x,y=r['x'],r['y'];v=E.values(r)
        summary=f"{len(v)} / {len(r['rows'])} 有效   ·   {r['unit']}"
        if v:summary+=f'     最小 {min(v):.6g}     最大 {max(v):.6g}     平均 {sum(v)/len(v):.6g}'
        a=[];errors=[]
        for rec in r['rows']:
            t=rec[x]
            if x=='end_s':
                t=(dt.datetime.fromisoformat(r['start'])+dt.timedelta(seconds=float(t))).strftime('%Y-%m-%d %H:%M') if 'start' in r else f'{float(t)/3600:.5g} h'
            ref=rec.get('ras_'+y);diff=''
            if ref is not None:
                diff=float(rec[y])-float(ref);errors.append(abs(diff));diff=f'{diff:.6g}'
            a.append((t,'缺测' if rec[y] is None else f'{float(rec[y]):.9g}',f'{float(ref):.8g}' if ref else '',diff,rec.get('balance_m3','')))
        if errors:summary+=f'    最大差 {max(errors):.6g} ＠ {a[errors.index(max(errors))][0]}'
        self.stats.configure(text=summary+('   ·   表格预览前 3000 行' if len(a)>3000 else ''))
        reset(self.result,a[:3000])
    def plot(self):self.draw_chart(self.canvas,self.active)
    @staticmethod
    def draw_chart(c,r):
        c.delete('all');w=c.winfo_width();h=c.winfo_height()
        if not r or min(w,h)<40:return
        key=r['y'];a=r['rows'];vals=E.values(r)
        if not vals:return
        ref='ras_'+key
        if ref in a[0]:vals.extend(float(q[ref]) for q in a)
        lo,hi=min(vals),max(vals);margin=max(.0001,(hi-lo)*.08);lo-=margin;hi+=margin
        for j in range(5):
            y=29+(h-65)*j/4
            c.create_line(86,y,w-38,y,fill='#e1eaf0');c.create_text(79,y,text=f'{hi-(hi-lo)*j/4:.5g}',anchor='e',fill=NAV)
        times=[float(q[r['x']]) for q in a];left,right=min(times),max(times)
        def px(t):return 86+(w-124)*(t-left)/(right-left or 1)
        for j in range(6):
            t=left+(right-left)*j/5
            label=f'{t/3600:.3g} h' if r['x']=='end_s' else f'{t:.5g}'
            c.create_text(px(t),h-16,text=label,fill=NAV)
        for field,color in [(key,TEAL),(ref,'#cf6226')]:
            if field not in a[0]:continue
            c.create_text(86 if field==key else 220,13,text=('当前序列' if field==key else 'HEC-RAS 原版')+'  '+r['unit'],anchor='w',fill=color)
            pts=[]
            def flush():
                if len(pts)>1:c.create_line(*pts,fill=color,width=2,dash=(6,4) if field==ref else ())
                elif pts:
                    xx,yy=pts[0];c.create_oval(xx-3,yy-3,xx+3,yy+3,fill=color)
                pts.clear()
            for t,q in zip(times,a):
                if q[field] is None:flush();continue
                pts.append((px(t),29+(h-65)*(hi-float(q[field]))/(hi-lo)))
            flush()
    def export(self):
        if not self.active:return
        name=fd.asksaveasfilename(defaultextension='.csv',confirmoverwrite=False)
        if name:
            with open(name,'x',encoding='utf-8-sig',newline='') as f:
                a=self.active['rows'];writer=csv.DictWriter(f,fieldnames=list(a[0]));writer.writeheader();writer.writerows(a)
            self.status.set('已导出 '+name)
    def write(self):
        if not self.active or not self.idle():return
        r=self.active
        if r['x']!='end_s':raise ValueError('纵剖面请使用 CSV，DSS 写出仅适用规则时间序列')
        win=tk.Toplevel(self);win.title('新建 DSS 文件 · 保留已有文件');win.transient(self);win.grab_set()
        box=ttk.Frame(win,padding=20);box.pack()
        note(box,'选择输出版本和时间语义，步长按序列自动填入。不会覆盖已有 DSS 文件。')
        f=row(box);ver=tk.StringVar(value='DSS7');select(f,ver,10)['values']=['DSS6','DSS7']
        kind=tk.StringVar(value=r.get('kind','INST-VAL'));select(f,kind,16)['values']=['INST-VAL','PER-AVER','PER-CUM']
        path=tk.StringVar(value=r['label'] if r['label'].startswith('/') else f"/CAMPUS/OUTPUT/{'STAGE' if r['unit']=='M' else 'PRECIP-INC' if r['unit'] in ('INCHES','MM') else 'FLOW'}//1HOUR/RESULT/")
        start=tk.StringVar(value=r.get('start','')[:16])
        for title,var in [('六段记录路径',path),('首个值的时刻，例如 2026-01-01T01:00',start)]:
            note(box,title);ttk.Entry(box,textvariable=var,width=60).pack(fill='x')
        def submit():
            name=fd.asksaveasfilename(parent=win,defaultextension='.dss',confirmoverwrite=False)
            if name:
                args=(r,name,int(ver.get()[-1]),path.get(),start.get(),kind.get())
                win.destroy();self.task('写入并回读校验',lambda j:j.write(*args),self.status.set)
        btn(row(box),'选择新文件并写出',submit,True)
if __name__=='__main__':Studio().mainloop()
