"""SI inputs for instantaneous headwater ordinates and off-channel storage."""
import numpy as np
import csv

def read_series(path):
    series={}
    with open(path,encoding='utf-8-sig',newline='') as f:
        rows=csv.DictReader(f)
        if rows.fieldnames!=['edge_id','time_s','flow_m3s']:raise ValueError('需要 edge_id,time_s,flow_m3s')
        for row in rows:
            key=str(int(row['edge_id'])-1)
            series.setdefault(key,[]).append([float(row['time_s']),float(row['flow_m3s'])])
    if not series:raise ValueError('入流过程为空')
    return series

def forcing(edges,incoming,steps,dt,q,rise,series):
    sources={str(e['edge']) for e in edges if e['up'] not in incoming}
    if series is not None and set(series)!=sources:raise ValueError('请为每个源头河段提供一条过程，河段编号从 1 开始')
    out=np.zeros((steps+1,len(edges)))
    for i,e in enumerate(edges):
        key=str(e['edge'])
        if key not in sources:continue
        if series is None:
            out[:,i]=np.linspace(q,q*(1+rise),steps+1)
            continue
        a=np.asarray(series[key],float)
        if a.ndim!=2 or a.shape[1]!=2 or len(a)<2 or not np.isfinite(a).all() or a[0,0]!=0 or a[-1,0]<steps*dt or (np.diff(a[:,0])<=0).any() or (a[:,1]<0).any():
            raise ValueError('入流须从 0 秒开始、时间递增、覆盖全程且非负')
        times=dt*np.arange(steps+1)
        if not np.allclose(a[:,0]/dt,np.rint(a[:,0]/dt),rtol=0,atol=1e-8):
            raise ValueError('请减小时间步，使入流折点落在计算时刻，避免漏掉洪峰')
        out[:,i]=np.interp(times,*a.T)
    return out

def zones(x,z,channel,floodplain,relief):
    if floodplain is None:return [(0.,channel)]
    if not (.001<=floodplain<=1 and 0<relief<=100):raise ValueError('请检查滩地糙率和相对岸高')
    # Follow connected low ground from the surveyed channel centre, not an isolated pit.
    center=int(np.argmin(abs(x-x[-1]*.5)))
    near=np.flatnonzero(abs(x-x[center])<=.1*x[-1])
    thalweg=near[np.argmin(z[near])]
    mark=z[thalweg]+relief
    l=np.flatnonzero(z[:thalweg]>=mark);r=np.flatnonzero(z[thalweg+1:]>=mark)
    if not len(l) or not len(r):raise ValueError('无法识别两岸，请复核相对岸高或加宽断面')
    def cross(a,b):
        return float(x[a]+(mark-z[a])*(x[b]-x[a])/(z[b]-z[a]))
    left=cross(l[-1],l[-1]+1);right=cross(thalweg+r[0]+1,thalweg+r[0])
    if not 0<left<right<x[-1]:raise ValueError('岸线在采样边界，请加宽断面')
    return [(0.,floodplain),(left,channel),(right,floodplain)]

def pocket_inputs(pockets,n):
    out=[[] for _ in range(n)]
    for p in pockets:
        sid=p['sid']
        if type(sid)!=int or not 0<=sid<n or len(out[sid])>=8:raise ValueError('堤后区域编号或数量错误')
        xy=np.asarray(p['profile'],float);crest=float(p['crest_m']);co=float(p['coefficient'])
        if xy.ndim!=2 or xy.shape[1]!=2 or not 2<=len(xy)<=10000 or not np.isfinite(xy).all() or not np.isfinite([crest,co]).all() or co<=0 or not (np.diff(xy[:,0])>0).all() or crest<xy[:,1].min():
            raise ValueError('堤后独立地形或堰顶高程无效')
        out[sid].append(f'{crest} {co} {len(xy)} '+' '.join(map(str,xy.ravel())))
    return out
