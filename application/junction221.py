"""Split receiving polylines only at tributary outlets. Interior crossings stay separate."""
import numpy as np
def split_tributaries(lines,tolerance):
    if not np.isfinite(tolerance) or tolerance<=0:raise ValueError('请选择正吸附距离')
    result=[np.array(x,float,copy=True) for x in lines]
    boxes=np.array([[*a.min(axis=0),*a.max(axis=0)] for a in result])
    breaks={}
    for i,line in enumerate(result):
        p=line[-1]
        targets=[]
        for j in np.flatnonzero(((boxes[:,:2]-tolerance<=p)&(boxes[:,2:]+tolerance>=p)).all(axis=1)):
            if i==j:continue
            a=result[j]
            if min(np.linalg.norm(a[0]-p),np.linalg.norm(a[-1]-p))<=tolerance:continue
            d=np.diff(a,axis=0);l=(d*d).sum(axis=1)
            if (l==0).any():raise ValueError('重复顶点')
            t=np.clip(((p-a[:-1])*d).sum(axis=1)/l,0,1)
            near=a[:-1]+d*t[:,None];dist=np.linalg.norm(near-p,axis=1)
            for k in np.flatnonzero(dist<=tolerance):
                pos=k+t[k]
                if not targets or targets[-1][0]!=j or abs(targets[-1][1]-pos)>1e-10:
                    targets.append((j,pos,near[k]))
        if len(targets)>1:raise ValueError(f'河段 {i+1} 有多个候选汇口，请缩小吸附距离')
        if targets:
            j,pos,pt=targets[0];breaks.setdefault(j,[]).append((pos,pt));line[-1]=pt
    out=[]
    for i,a in enumerate(result):
        left=0;start=a[0]
        for pos,pt in sorted(breaks.get(i,[]),key=lambda x:x[0])+[(len(a)-1,a[-1])]:
            if pos==left:continue
            out.append(np.vstack([start,a[int(left)+1:int(np.ceil(pos))],pt]))
            left=pos;start=pt
    return out
