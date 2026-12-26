"""Modal working copy, committed only after validating the complete reach."""
import copy,tkinter as tk
from tkinter import ttk,filedialog as fd,messagebox as mb,simpledialog
from pathlib import Path
import compound as C
from engine import BUILD

def open_model(app):
    slug=C.CASES.get(app.mode.get())
    model=C.parse((BUILD/'M21'/f'{slug}.in').read_text()) if slug else copy.deepcopy(app.obj.get('compound') or C.example())
    win=tk.Toplevel(app);win.title('断面与边界 · 单河段工作副本');win.transient(app);win.grab_set()
    top=ttk.Frame(win);top.pack(fill='x',padx=10,pady=8)
    idx=tk.IntVar(value=1)
    picker=ttk.Combobox(top,width=6,state='readonly',textvariable=idx)
    ttk.Label(top,text='断面序号').pack(side='left');picker.pack(side='left')
    tabs=ttk.Notebook(win);tabs.pack(fill='both',expand=True,padx=10)
    geo=ttk.Frame(tabs);bc=ttk.Frame(tabs)
    tabs.add(geo,text='断面几何与糙率');tabs.add(bc,text='等时距边界')
    fields={}
    for panel,labels in [(geo,[('dx','至下游 m'),('h','初始水位 m'),('q','流量 m³/s')]),(bc,[('dt','时段秒数')])]:
        f=ttk.Frame(panel);f.pack(fill='x',pady=6)
        for k,label in labels:
            ttk.Label(f,text=label).pack(side='left')
            fields[k]=tk.StringVar();ttk.Entry(f,width=15,textvariable=fields[k]).pack(side='left',padx=5)
    wall=tk.IntVar()
    ttk.Checkbutton(geo,text='允许超出测线高程时以竖墙封闭',variable=wall).pack(anchor='w')
    canvas=tk.Canvas(geo,height=165,bg='#edf6fa',highlightthickness=0);canvas.pack(fill='x')
    texts={}
    for panel,labels in [(geo,[('points','横距 m   高程 m'),('zones','分区起点 m   曼宁 n')]),(bc,[('bc','入流 m³/s   尾水位 m（有曲线时填 0）'),('rating','尾水位 m   出流 m³/s（可留空）')])]:
        for key,label in labels:
            col=ttk.Frame(panel);col.pack(side='left',fill='both',expand=True,padx=4)
            ttk.Label(col,text=label).pack(anchor='w')
            t=texts[key]=tk.Text(col,width=44,height=14,wrap='none',undo=True)
            bar=ttk.Scrollbar(col,command=t.yview);bar.pack(side='right',fill='y')
            t.configure(yscrollcommand=bar.set);t.pack(fill='both',expand=True)
    def put(key,values):
        t=texts[key];t.delete('1.0','end');t.insert('end',C.format_pairs(values));t.edit_reset()
    def get(k):return C.pairs(texts[k].get('1.0','end'))
    def draw():
        pts=get('points');a,b=zip(*pts);h=float(fields['h'].get())
        w=max(canvas.winfo_width(),600)
        x=lambda u:15+(w-30)*(u-min(a))/(max(a)-min(a) or 1)
        y=lambda v:145-125*(v-min(b))/(max(max(b),h)-min(b) or 1)
        canvas.delete('all')
        canvas.create_line(15,y(h),w-15,y(h),fill='#138bcc',width=2)
        for u,n in get('zones'):
            canvas.create_line(x(u),20,x(u),150,dash=(3,3),fill='#cb7321')
            canvas.create_text(x(u),9,text=str(n),anchor='w')
        canvas.create_line(*[(x(u),y(v)) for u,v in pts],fill='#145345',width=2)
    def show():
        r=model['sections'][current]
        for k in ('dx','h','q'):fields[k].set(str(r[k]))
        for k in ('points','zones'):put(k,r[k])
        wall.set(r['walls']);idx.set(current+1);draw()
    def load(m):
        nonlocal model,current
        model=m;current=0;picker['values']=list(range(1,len(m['sections'])+1))
        fields['dt'].set(str(m['dt']))
        for k in ('bc','rating'):put(k,m[k])
        show()
    def commit():
        r=dict(dx=float(fields['dx'].get()),h=float(fields['h'].get()),q=float(fields['q'].get()),
               walls=wall.get(),points=get('points'),zones=get('zones'))
        model['sections'][current]=r
    def switch(event):
        nonlocal current
        try:commit()
        except Exception:idx.set(current+1);raise
        current=idx.get()-1;show()
    def apply():
        commit();model.update(dt=float(fields['dt'].get()),bc=get('bc'),rating=get('rating'))
        C.encode(model)
        app.obj['compound']=model;app.mode.set(C.CUSTOM);app.set_mode();win.destroy()
    def import_file():
        name=fd.askopenfilename(parent=win,filetypes=[('RAS 几何或 box21','*.g?? *.in')])
        if not name:return
        if name.lower().endswith('.in'):m=C.parse(Path(name).read_text('utf-8-sig'))
        else:
            reaches=C.read_ras(name);names=list(reaches)
            n=simpledialog.askinteger('选择河段','\n'.join(f'{i+1}  {v}' for i,v in enumerate(names))+'\n初始水深 1 m、零流量和恒定尾水均为占位，请按工程修改。',parent=win,minvalue=1,maxvalue=len(names))
            if not n:return
            m=reaches[names[n-1]]
        if mb.askyesno('载入','替换当前工作副本？未应用的修改会丢失。',parent=win):load(m)
    current=0;picker.bind('<<ComboboxSelected>>',switch)
    for title,fn in [('导入 RAS / box21',import_file),('刷新预览',draw),('应用到工程',apply),('取消',win.destroy)]:
        ttk.Button(top,text=title,command=fn).pack(side='left',padx=5)
    load(model);canvas.bind('<Configure>',lambda e:draw() if canvas.winfo_ismapped() else None)
    return win
