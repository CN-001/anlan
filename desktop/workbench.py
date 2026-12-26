"""Chinese desktop client. All numerical work runs in the native process."""
import csv,io,json,queue,subprocess,sys,threading
from pathlib import Path
from ex1 import scenario
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
ROOT=Path(__file__).resolve().parents[1]
EX1=ROOT/'fixtures/RAS/EX1/raw/EX1.g01'
DEMO=ROOT/'examples/M19/demo.in'
MIXED=ROOT/'build/M19/box.in'
TEAL='#00776e'
INK='#12344a'
class Workbench(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title('水利工程一体化计算平台  ·  M1.9 技术预览')
        self.geometry('1120x740');self.minsize(910,610)
        self.configure(bg='#f1f5f7')
        self.option_add('*Font','{Microsoft YaHei UI} 10')
        self.proc=None;self.results=[];self.messages=queue.Queue()
        self.path=DEMO;self.selected=tk.StringVar();self.steps=tk.StringVar(value='6')
        self.variable=tk.StringVar(value='水位 (m)')
        self.status=tk.StringVar(value='就绪')
        top=tk.Frame(self,bg=INK);top.pack(fill='x')
        tk.Label(top,text='水利工程一体化计算平台',bg=INK,fg='white',font=('Microsoft YaHei UI',16,'bold'),padx=22,pady=16).pack(side='left')
        tk.Label(top,text='一维非恒定流    /    M1.9  技术预览',bg=INK,fg='#b6d4de',padx=22).pack(side='right')
        tk.Label(self,textvariable=self.status,bg='#dce9ed',fg=INK,anchor='w',padx=16,pady=7).pack(side='bottom',fill='x')
        rail=tk.Frame(self,bg='white',padx=16,pady=15);rail.pack(side='left',fill='y')
        def label(s):
            tk.Label(rail,text=s,fg=INK,bg='white',anchor='w',font=('Microsoft YaHei UI',11,'bold')).pack(fill='x',pady=(10,6))
        def button(s,fn):
            b=ttk.Button(rail,text=s,command=fn,width=23,padding=6);b.pack(fill='x',pady=3);return b
        label('工程与数据')
        button('双支流 · 不规则断面',lambda:self.load(DEMO))
        button('EX1 · 工程断面试算',lambda:self.load(EX1))
        button('Mixed Flow · 原版对标',lambda:self.load(MIXED))
        button('打开计算文件…',self.open_input)
        button('浏览 DSS6 / DSS7…',self.catalog)
        label('每时段计算子步数')
        self.entry=ttk.Entry(rail,textvariable=self.steps,width=15);self.entry.pack(fill='x',pady=4)
        self.go=tk.Button(rail,text='运行计算',command=self.run,bg=TEAL,fg='white',relief='flat',pady=8)
        self.go.pack(fill='x',pady=(10,4))
        self.stop=button('取消计算',self.cancel);self.stop.configure(state='disabled')
        self.save=button('导出全部结果 CSV…',self.export);self.save.configure(state='disabled')
        self.bar=ttk.Progressbar(rail,mode='indeterminate');self.bar.pack(fill='x',pady=12)
        tk.Label(rail,text='湿床联立模型\n仅供研究与教学验证',fg='#637987',bg='white',justify='left').pack(anchor='w')
        body=tk.Frame(self,bg='#f1f5f7',padx=18,pady=12);body.pack(fill='both',expand=True)
        self.heading=tk.Label(body,fg=INK,bg='#f1f5f7',font=('Microsoft YaHei UI',14,'bold'))
        self.heading.pack(anchor='w',pady=(0,8))
        controls=tk.Frame(body,bg='#f1f5f7');controls.pack(fill='x')
        self.pick=ttk.Combobox(controls,textvariable=self.selected,state='readonly',width=25)
        self.pick.pack(side='left')
        field=ttk.Combobox(controls,textvariable=self.variable,values=['水位 (m)','流量 (m³/s)'],state='readonly',width=15)
        field.pack(side='left',padx=8)
        for b in (field,self.pick):b.bind('<<ComboboxSelected>>',self.show)
        self.stats=tk.Label(controls,bg='#f1f5f7',fg=TEAL);self.stats.pack(side='right')
        self.chart=tk.Canvas(body,bg='white',highlightthickness=0,height=275)
        self.chart.pack(fill='both',expand=True,pady=12)
        self.chart.bind('<Configure>',self.plot)
        frame=ttk.Frame(body);frame.pack(fill='both',expand=True)
        self.gridview=ttk.Treeview(frame,columns=('t','h','q','v','e'),show='headings',height=8)
        for k,title in zip(self.gridview['columns'],('时刻 (h)','水位 (m)','流量 (m³/s)','河段蓄量 (m³)','全网残差 (m³)')):
            self.gridview.heading(k,text=title);self.gridview.column(k,width=119,anchor='center')
        scroll=ttk.Scrollbar(frame,command=self.gridview.yview);scroll.pack(side='right',fill='y')
        self.gridview.configure(yscrollcommand=scroll.set);self.gridview.pack(fill='both',expand=True)
        self.protocol('WM_DELETE_WINDOW',self.close_app)
        self.load(DEMO);self.after(80,self.poll)
    def open_input(self):
        name=filedialog.askopenfilename(filetypes=[('隐式河网输入','*.in')])
        if name:self.load(Path(name))
    def load(self,path):
        if self.proc:return
        try:
            if path==EX1:
                n,dt,m,k,lim,power,transition=scenario(path).splitlines()[0].split()
            else:
                with path.open(encoding='utf-8-sig') as f:
                    n,dt,m,k,lim,power,transition=f.readline().split()
            self.steps.set(str(int(k)));self.path=path
        except Exception as exc:
            messagebox.showerror('无法加载','请选择 box 格式的输入文件。\n'+str(exc));return
        self.results=[];self.series={};self.selected.set('');self.pick.configure(values=[])
        self.save.configure(state='disabled');self.show()
        self.heading.configure(text=f'{path.name}    /    {m} 条河段    ·    {n} 个时段    ·    Δt {dt} s')
        self.status.set('EX1 几何 · 人工边界与统一糙率，非原版动态工况' if path==EX1 else str(path))
    def run(self):
        if self.proc:return
        try:
            lines=(scenario(self.path) if self.path==EX1 else self.path.read_text('utf-8-sig')).splitlines()
            header=lines[0].split();k=int(self.steps.get())
            if not 1<=k<=100000:raise ValueError('子步数应为 1 至 100000 的整数')
            header[3]=str(k);lines[0]=' '.join(header)
            self.start([ROOT/'build/dynamic1d.exe','box'],'\n'.join(lines),'solve')
        except Exception as e:messagebox.showerror('运行失败',str(e))
    def catalog(self):
        if self.proc:return
        name=filedialog.askopenfilename(filetypes=[('HEC-DSS','*.dss')])
        if name:self.start([sys.executable,ROOT/'tools/dss_bridge.py','catalog',name],None,'catalog')
    def start(self,cmd,data,kind):
        self.cancelled=False
        reference=kind=='solve' and self.path==MIXED
        self.proc=p=subprocess.Popen(cmd,cwd=ROOT,text=True,encoding='utf8',errors='replace',
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,creationflags=subprocess.CREATE_NO_WINDOW)
        self.entry.configure(state='disabled');self.go.configure(state='disabled');self.stop.configure(state='normal')
        self.status.set('正在计算…' if kind=='solve' else '正在读取 DSS 目录…');self.bar.start()
        def worker():
            try:
                out,err=p.communicate(data)
                if p.returncode:raise ValueError(err[-500:])
                result=json.loads(out) if kind=='catalog' else list(csv.DictReader(io.StringIO(out),delimiter='\t'))
                if reference and MIXED.with_name('wave.csv').exists():
                    with MIXED.with_name('wave.csv').open() as f:
                        ref=list(csv.DictReader(f))
                    if len(ref)!=len(result):raise ValueError('对标记录数量不一致')
                    for row,orig in zip(result,ref):
                        if any(row[k]!=orig[k] for k in ('reach','cell','end_s')):raise ValueError('对标时刻或断面不一致')
                        for k in ('ras_stage_m','ras_Q_m3s'):row[k]=orig[k]
                self.messages.put((kind,result))
            except Exception as exc:self.messages.put(('error',str(exc)))
        threading.Thread(target=worker,daemon=True).start()
    def cancel(self):
        if self.proc:self.cancelled=True;self.proc.terminate()
    def close_app(self):
        self.cancel();self.destroy()
    def poll(self):
        self.after(80,self.poll)
        try:kind,data=self.messages.get_nowait()
        except queue.Empty:return
        self.proc=None;self.entry.configure(state='normal');self.bar.stop();self.go.configure(state='normal');self.stop.configure(state='disabled')
        if self.cancelled:self.status.set('已取消，保留上一次成功结果');return
        if kind=='error':
            self.status.set('失败，请检查输入');messagebox.showerror('计算或读取失败',data);return
        if kind=='catalog':
            win=tk.Toplevel(self);win.title(f"DSS{data['version']} · {len(data['records'])} 条记录")
            box=tk.Text(win,width=100,height=25,wrap='none');box.pack(fill='both',expand=True)
            box.insert('end','\n'.join(data['records']));box.configure(state='disabled')
            self.status.set(win.title());return
        self.results=data;self.series={}
        for r in data:
            key=f"河段 {int(r['reach'])+1}   /   断面 {int(r['cell'])+1}"
            self.series.setdefault(key,[]).append(r)
        self.pick.configure(values=list(self.series));self.pick.current(112 if 'ras_stage_m' in data[0] and len(self.series)>112 else 0)
        self.save.configure(state='normal');self.show()
        self.status.set(f'完成    ·    {len(data):,} 行    ·    {self.path.name}    ·    每时段 {self.steps.get()} 子步'+('    ·    人工边界与统一糙率' if self.path==EX1 else ''))
    def show(self,*_):
        self.gridview.delete(*self.gridview.get_children())
        a=self.series.get(self.selected.get(),[])
        for r in a:
            self.gridview.insert('','end',values=(f"{float(r['end_s'])/3600:.4f}",f"{float(r['stage_m']):.5f}",f"{float(r['Q_m3s']):.5f}",f"{float(r['storage_m3']):.3f}",f"{float(r['balance_m3']):.2e}"))
        self.plot()
    def plot(self,*_):
        c=self.chart;c.delete('all');w=c.winfo_width();h=c.winfo_height()
        a=self.series.get(self.selected.get(),[])
        if not a:
            self.stats.configure(text='');c.create_text(w/2,h/2,text='选择左侧样本，运行计算后查看过程线',fill='#648191');return
        key='stage_m' if self.variable.get().startswith('水位') else 'Q_m3s'
        y=[float(r[key]) for r in a];lo,hi=min(y),max(y)
        self.stats.configure(text=f'最小 {lo:.4f}    最大 {hi:.4f}')
        ref=[float(r['ras_'+key]) for r in a] if 'ras_'+key in a[0] else []
        if ref:
            lo=min(lo,min(ref));hi=max(hi,max(ref))
            diff=[abs(x-z) for x,z in zip(y,ref)]
            self.stats.configure(text=f'最大差 {max(diff):.5f}  ·  第 {diff.index(max(diff))+1} 小时')
        span=max(hi-lo,.001);lo-=.08*span;hi+=.08*span
        for i in range(5):
            py=20+(h-58)*i/4
            c.create_line(83,py,w-22,py,fill='#e0e9ee')
            c.create_text(74,py,text=f'{hi-(hi-lo)*i/4:.4f}',anchor='e',fill='#45606e')
        last=float(a[-1]['end_s'])
        for i in range(6):c.create_text(83+(w-105)*i/5,h-18,text=f'{last*i/18000:.2f} h',fill='#45606e')
        xy=[(83+(w-105)*float(r['end_s'])/last,20+(h-58)*(hi-v)/(hi-lo)) for r,v in zip(a,y)]
        if len(xy)>1:c.create_line(*xy,fill=TEAL,width=2)
        if ref:
            curve=[(pt[0],20+(h-58)*(hi-v)/(hi-lo)) for pt,v in zip(xy,ref)]
            c.create_line(*curve,fill='#bf5b12',width=2,dash=(5,4))
            c.create_text(85,9,text='实线  平台计算',fill=TEAL,anchor='w')
            c.create_text(210,9,text='虚线  HEC-RAS',fill='#bf5b12',anchor='w')
        x,y=xy[-1];c.create_oval(x-3,y-3,x+3,y+3,fill=TEAL,outline='')
    def write_csv(self,path):
        with Path(path).open('x',encoding='utf-8-sig',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=list(self.results[0]));writer.writeheader();writer.writerows(self.results)
    def export(self):
        path=filedialog.asksaveasfilename(defaultextension='.csv',confirmoverwrite=False)
        if path:
            try:self.write_csv(path);self.status.set('已导出 '+path)
            except OSError as exc:messagebox.showerror('请使用新文件名',str(exc))
if __name__=='__main__':
    app=Workbench();app.after(300,app.run);app.mainloop()
