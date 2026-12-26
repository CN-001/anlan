"""Single reach editor model. All station pairs and flow boundaries in SI."""
import math,re
from pathlib import Path

CASES={'177 断面 · 缓流':'subcritical','177 断面 · 混合流':'mixed'}
CUSTOM='分区断面建模'
def check(ok,msg):
    if not ok:raise ValueError(msg)
def pairs(text):
    a=[]
    for line in text.splitlines():
        if not line.strip():continue
        x,y=map(float,line.replace(',',' ').split())
        check(math.isfinite(x) and math.isfinite(y),'数值必须有限')
        a.append([x,y])
    return a
def format_pairs(a):
    return '\n'.join(f'{x}   {y}' for x,y in a)
def parse(text):
    lines=iter(text.strip().splitlines())
    count,dt,m,steps,limit,power,transition=next(lines).split()
    down,n=map(int,next(lines).split())
    check(m=='1' and down==-1 and 2<=n<=10000,'编辑器仅导入单河段 box21')
    sections=[]
    for i in range(n):
        row=next(lines).split()
        dx,bed,rough,w,h,q=map(float,row[:6])
        check(w==0,'请选择分区点列断面')
        j=7+2*int(row[6])
        check(len(row)==j+2+2*int(row[j+1]),'糙率分区数量不符')
        sections.append(dict(dx=dx,h=h,q=q,points=list(map(list,zip(map(float,row[7:j:2]),map(float,row[8:j:2])))),
            walls=int(row[j]),zones=list(map(list,zip(map(float,row[j+2::2]),map(float,row[j+3::2]))))))
    row=next(lines).split()
    check(len(row)==1+2*int(row[0]),'尾水曲线数量不符')
    rating=list(map(list,zip(map(float,row[1::2]),map(float,row[2::2]))))
    bc=pairs('\n'.join(lines))
    check(len(bc)==int(count)+1,'边界时刻数不符')
    return dict(dt=float(dt),steps=int(steps),limit=float(limit),power=float(power),transition=float(transition),
                sections=sections,rating=rating,bc=bc)
def encode(model,factor=1):
    s=model['sections'];bc=model['bc'];rc=model['rating']
    check(len(s)>=2 and len(bc)>=2 and model['dt']>0 and model['steps']>0 and factor>0,'至少两个断面和两帧边界，步长与倍率须为正')
    check(len(rc)!=1 and all(x<u and y<=v for (x,y),(u,v) in zip(rc,rc[1:])),'尾水曲线水位严格递增，流量非降')
    lines=[[len(bc)-1,model['dt'],1,model['steps'],model['limit'],model['power'],model['transition']],[-1,len(s)]]
    for i,r in enumerate(s):
        p=r['points'];zones=r['zones'];msg=f'断面 {i+1} '
        check(len(p)>=2 and all(a[0]<=b[0] for a,b in zip(p,p[1:])) and p[0][0]<p[-1][0],msg+'横距须按从左到右排列')
        bed=min(x[1] for x in p)
        check(r['h']>bed and (r['dx']>0 if i+1<len(s) else r['dx']==0),msg+'初始水位须高于河底，末断面间距为零，其他断面为正')
        check(zones and zones[0][0]==p[0][0] and zones[-1][0]<p[-1][0] and all(a[0]<b[0] for a,b in zip(zones,zones[1:])) and all(v>0 for _,v in zones),msg+'分区从最左端开始，起点严格递增，糙率为正')
        check(r['walls'] in [0,1] and (r['walls'] or r['h']<=min(p[0][1],p[-1][1])),msg+'初始水位越过端点，请核对测线和封闭假设')
        lines.append([r['dx'],bed,zones[0][1]*factor,0,r['h'],r['q'],len(p),*(v for pair in p for v in pair),
                      int(r['walls']),len(zones),*(v for x,n in zones for v in (x,n*factor))])
    lines.append([len(rc),*(v for pair in rc for v in pair)])
    lines.extend(bc)
    check(all(math.isfinite(x) for row in lines for x in row),'参数必须是有限数字')
    return '\n'.join(' '.join(map(str,row)) for row in lines)+'\n'
def example():
    sections=[]
    for j in range(5):
        z=(4-j)*.15
        sections.append(dict(dx=300 if j<4 else 0,h=2+z,q=12,walls=0,
          points=[[x,y+z] for x,y in [(0,5),(6,2.3),(16,2.2),(19,0),(29,0),(32,2.2),(48,2.5),(56,5)]],
          zones=[[0,.065],[16,.03],[32,.075]]))
    return dict(sections=sections,dt=60,steps=6,limit=0,power=7,transition=1.32,
                rating=[[0,0],[2,12],[3,50],[5,200]],bc=[[12+60*math.sin(math.pi*j/120)**2,0] for j in range(121)])
def read_ras(path):
    path=Path(path)
    text=path.read_text('latin1')
    prj=next((p for p in path.parent.iterdir() if p.stem.lower()==path.stem.lower() and p.suffix.lower()=='.prj'),None)
    check(prj,'需要同名 RAS .prj 文件确定单位')
    units=prj.read_text('latin1').lower().splitlines()
    check('english units' in units or 'si units' in units,'无法确定长度单位')
    scale=.3048 if 'english units' in units else 1.
    reaches={}
    for reach in text.split('River Reach=')[1:]:
        name=reach.splitlines()[0].strip();sections=[]
        for b in reach.split('Type RM Length L Ch R =')[1:]:
            header=b.splitlines()[0].split(',')
            check(header[0].strip()=='1' and 'Levee=' not in b and 'Ineff=' not in b and 'Blocked Obstruction=' not in b,'含构筑物、堤防或无效流区，请使用专门适配器')
            def fixed(tag,num):
                rows=b.split(tag,1)[1].splitlines()
                count=int(rows[0].split(',')[0]);v=[]
                for line in rows[1:]:
                    for j in range(0,len(line),8):v.append(line[j:j+8].strip())
                    if len(v)>=count*num:break
                return [v[j:j+num] for j in range(0,count*num,num)]
            pts=[[float(x)*scale,float(y)*scale] for x,y in fixed('#Sta/Elev=',2)]
            zones=[[float(x)*scale,float(n)] for x,n,_ in fixed('#Mann=',3)]
            sections.append(dict(dx=float(header[3] or '0')*scale,h=min(y for x,y in pts)+1,q=0,walls=0,points=pts,zones=zones))
        if len(sections)>=2:
            sections[-1]['dx']=0
            reaches[name]=dict(sections=sections,dt=60,steps=6,limit=0,power=7,transition=1.32,
                rating=[],bc=[[0,sections[-1]['h']] for j in range(11)])
    check(reaches,'未找到可编辑河段')
    return reaches
