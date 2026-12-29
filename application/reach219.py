import math,json,re,h5py,numpy as np
from pathlib import Path
def check(ok,msg):
    if not ok:raise ValueError(msg)
def encode(model,factor=1):
    s=model['sections'];bc=model['bc'];rc=model['rating']
    check(len(s)>=2 and len(bc)>=2 and model['dt']>0 and model['steps']>0 and factor>0,'至少两个断面和两帧边界，步长与倍率须为正')
    check(len(rc)!=1 and all(x<u and y<=v for (x,y),(u,v) in zip(rc,rc[1:])),'尾水曲线水位严格递增，流量非降')
    lines=[[len(bc)-1,model['dt'],1,model['steps'],model['limit'],model['power'],model['transition']],[-1,len(s)]]
    split=model.get('split');exchange=model.get('exchange')
    if exchange is not None:
        check(split is None and exchange in (0,1),'交换模型参数冲突')
        lines[0].extend([23,int(exchange)])
    if split is not None:
        check(split in (0,1),'分区模式无效')
        lines[0].append(int(split))
    for i,r in enumerate(s):
        p=r['points'];zones=r['zones'];msg=f'断面 {i+1} '
        check(len(p)>=2 and all(a[0]<=b[0] for a,b in zip(p,p[1:])) and p[0][0]<p[-1][0],msg+'横距须按从左到右排列')
        bed=min(x[1] for x in p)
        check(r['h']>bed and (r['dx']>0 if i+1<len(s) else r['dx']==0),msg+'初始水位须高于河底，末断面间距为零，其他断面为正')
        check(zones and zones[0][0]==p[0][0] and zones[-1][0]<p[-1][0] and all(a[0]<b[0] for a,b in zip(zones,zones[1:])) and all(v>0 for _,v in zones),msg+'分区从最左端开始，起点严格递增，糙率为正')
        check(r['walls'] in [0,1] and (r['walls'] or r['h']<=min(p[0][1],p[-1][1])),msg+'初始水位越过端点，请核对测线和封闭假设')
        lines.append([r['dx'],bed,zones[0][1]*factor,0,r['h'],r['q'],len(p),*(v for pair in p for v in pair),
                      int(r['walls']),len(zones),*(v for x,n in zones for v in (x,n*factor))])
        if exchange is not None:
            if exchange:
                first=r.get('first',0)
                check(first in (0,1,2) and first+len(zones)<=3 and all(r[k]>0 if r['dx'] else r[k]==0 for k in ('left','right')),msg+'请核对三区长度及分区顺序')
                lines[-1].extend([int(first),r['left'],r['right']])
            limits=r.get('limits',[]);ponds=r.get('ponds',[])
            if limits:
                check(len(limits)==7 and limits[0]>=0 and p[0][0]<=limits[1]<limits[4]<=p[-1][0] and all(limits[k] in (0,1) for k in (3,6)),msg+'请核对无效流区范围和永久标志')
            check(len(ponds)<=8,msg+'最多八个堤后区')
            lines[-1].extend([int(bool(limits)),*limits,len(ponds)])
            for crest,coef,pts in ponds:
                check(coef>0 and 2<=len(pts)<=10000 and pts[0][0]<pts[-1][0] and all(a[0]<=b[0] for a,b in zip(pts,pts[1:])),msg+'堤后地形或交换系数错误')
                lines[-1].extend([crest,coef,len(pts),*(v for pair in pts for v in pair)])
        if split is not None:
            check(len(zones)==3 and all(r[k]>0 if i+1<len(s) else r[k]==0 for k in ('left','right')),msg+'须有左滩、主槽、右滩三区及有效长度')
            lines[-1].extend([r['left'],r['right']])
    lines.append([len(rc),*(v for pair in rc for v in pair)])
    lines.extend(bc)
    check(all(math.isfinite(x) for row in lines for x in row),'参数必须是有限数字')
    return '\n'.join(' '.join(map(str,row)) for row in lines)+'\n'
ft=.3048
def vals(block,label,width=8):
    length,tail=block.split(label+'=',1)[1].split('\n',1)
    count=int(length)*(2 if label.endswith('SE') else 1)
    result=[]
    for line in tail.splitlines():
        result.extend(float(line[i:i+width]) for i in range(0,len(line),width) if line[i:i+width].strip())
        if len(result)==count:return result
    raise ValueError(label)
def field(block,key):return block.split(key+'=',1)[1].splitlines()[0].strip()
def sections(g,ids,h,q):
    result=[]
    for j,i in enumerate(ids):
        a=g['Attributes'][i]
        k,n=g['Station Elevation Info'][i,:2]
        pts=(g['Station Elevation Values'][k:k+n].astype(float)*ft).tolist()
        k,n=g["Manning's n Info"][i,:2]
        zones=[[x*ft,v] for x,v in g["Manning's n Values"][k:k+n].astype(float) if x*ft<pts[-1][0]]
        zones=[list(z) for z in dict(zones).items()]
        r=dict(points=pts,zones=zones,walls=1,h=h[j] if h is not None else min(z for x,z in pts)+1,q=q[j])
        for col,key in enumerate(['left','dx','right'],5):r[key]=float(a[col])*ft if i!=ids[-1] else 0
        if len(zones)<3 and zones[0][0]>=float(a[8])*ft-1e-6:r['first']=1
        if 'Ineffective Info' in g:
            k,n=g['Ineffective Info'][i]
            if n:
                if n==2:
                    l,b=g['Ineffective Blocks'][k:k+2]
                    r['limits']=[0,float(l[1])*ft,float(l[2])*ft,int(l[3]),float(b[0])*ft,float(b[2])*ft,int(b[3])]
                    result.append(r)
                    continue
                x,y,z,flag=g['Ineffective Blocks'][k].tolist()
                assert n==1 and y*ft>=pts[-1][0]-1e-4
                r['limits']=[0,pts[0][0],0,0,x*ft,z*ft,flag]
        result.append(r)
    return result
def compile_model(geom,home,edits,steps=20,warm=36,opening=True,frames=1,ramp=1,smooth_start=False):
    raw=(home/'Muncie.g01').read_text('latin1')
    u=(home/'Muncie.u01').read_text('latin1')
    assert field(u,'Interval')=='1HOUR'
    hydro=vals(u,'Flow Hydrograph')
    q=np.interp(np.arange(289)/12,np.arange(len(hydro)),hydro)*ft**3
    slope=float(field(u,'Friction Slope'))
    g=geom['Cross Sections'];a=g['Attributes'][:]
    initial=float(field(u,'Initial Flow Loc').split(',')[-1])*ft**3
    assert 1<=ramp<=warm*frames
    xs=sections(g,range(len(a)),None,[initial]*len(a))
    for i,(points,rough) in edits.items():
        r=xs[i]
        r['points']=points
        k,n=g["Manning's n Info"][i,:2]
        r['zones']=[list(z) for z in dict((float(a)*ft,float(b)) for a,b in zip(g["Manning's n Values"][k:k+n,0],rough,strict=True) if float(a)*ft<points[-1][0]).items()]
        r['h']=min(z for x,z in points)+1
    assert frames in (1,2,4) and steps%frames==0
    start=np.linspace(initial,q[0],ramp+1)[:-1]
    if smooth_start:
        fraction=np.arange(ramp)/ramp
        start=initial+(q[0]-initial)*fraction**2*(3-2*fraction)
    bc=[[v,0] for v in [initial]*(warm*frames-ramp)+list(start)+list(np.interp(np.arange(288*frames+1)/frames,np.arange(289),q))]
    lines=encode(dict(sections=xs,bc=bc,dt=300//frames,steps=steps//frames,limit=0,power=7,transition=1.32,rating=[],exchange=1)).splitlines()
    lines[0]+=' 0.1524'
    sa=geom['Storage Areas']
    names=[r[0].decode() for r in sa['Attributes']]
    pools=[f'{slope} 1 {slope} {len(names)}']
    for k,n in sa['Volume Elevation Info']:
        table=sa['Volume Elevation Values'][k:k+n].astype(float)
        pools.append(' '.join(map(str,[0,n,*(x for v,z in table for x in [z*ft,v*43560*ft**3]),2,0,0,(len(bc)-1)*300//frames,0])))
    links=[];ids=[]
    for block in raw.split('\nConnection=')[1:]:
        ids.append(block.split(',')[0].strip())
        i,j=[names.index(field(block,'Connection '+side+' SA')) for side in ['Up','Dn']]
        c=float(field(block,'Conn Weir Coef'))
        profile=np.array(vals(block,'Conn Weir SE')).reshape(-1,2)
        segments=[((y+v)*ft/2,(u-x)*c*ft**1.5) for (x,y),(u,v) in zip(profile,profile[1:]) if u>x]
        links.append(' '.join(map(str,[i,j,len(segments),*(x for pair in segments for x in pair)])))
    controls=[]
    for block in raw.split('\nLateral Weir Pos=')[1:]:
        pool=names.index(field(block,'Lateral Weir End').split(',')[-1].strip())
        start=float(field(block,'Lateral Weir HW RS Station').split(',')[0])
        j=next(i for i,r in enumerate(a) if float(r[2])==start)
        c=float(field(block,'Lateral Weir Coef'))
        x,z=np.array(vals(block,'Lateral Weir SE')).reshape(-1,2).T
        pos=x[0]-float(field(block,'Lateral Weir Distance'))
        plan=(home/'Muncie.p01').read_text('latin1')
        breach=next((b for b in plan.split('Breach Loc=')[1:] if b.split(',')[3]=='True' and float(b.split(',')[2])==int(start)),None)
        if not opening:breach=None
        if breach:
            assert breach.split(',')[3]=='True'
            center,width,bottom,left,right,piping,cd,pipe,hours,cw=field(breach,'Breach Geom').split(',')
            assert piping=='True' and 0<float(cd)<=1 and float(hours)>0
            center=float(center);width=float(width)
            trigger=float(field(breach,'Breach Start').split(',')[1])
        if breach:
            sensor=j;origin=pos
            while origin+float(a[sensor][5])<center:
                origin+=float(a[sensor][5]);sensor+=1
            weight=(center-origin)/float(a[sensor][5])
        while pos<x[-1]:
            stop=min(x[-1],pos+float(a[j][5]))
            assert stop>pos
            lo=max(pos,x[0])
            cuts=list(np.linspace(lo,stop,9))
            if breach:
                cuts.extend(u for u in np.linspace(center-width/2-4,center+width/2+4,109) if lo<u<stop)
            cuts=sorted(set(cuts))
            for a0,b0 in zip(cuts,cuts[1:]):
                mid=(a0+b0)/2;dx=b0-a0
                sill=np.interp(mid,x,z)
                base=f'{sill*ft} {c*ft**1.5*dx} {pool}'
                if breach:
                    side=float(left if mid<center else right)
                    bottom_at=float(bottom)+max(0,abs(mid-center)-width/2)/side
                    if bottom_at<sill:
                        controls.append(f'0 {j} 11 {base} {trigger*ft} {float(hours)*3600} {float(bottom)*ft} {float(pipe)*ft} {abs(mid-center)*ft} {dx*ft} {width*ft} {side} {float(cd)} {float(cw)*dx*ft**1.5} {sensor} {weight}')
                        continue
                controls.append(f'0 {j} 6 {base}')
            j+=1;pos=stop
    assert len(names)==9 and ids[-2:]==['180','181'] and len(links)==10
    lines[3+len(xs):3+len(xs)]=[*pools,str(len(links)),*links,str(len(controls)),*controls]
    return '\n'.join(lines)+'\n',names,ids
