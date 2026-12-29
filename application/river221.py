"""Compile a committed GIS snapshot into the native implicit Saint-Venant solver."""
from application.gis220 import ROOT,Vault,fiona,h5py,np,subprocess,digest,staging
import io,json,uuid,os
from application.boundaries import forcing,zones,pocket_inputs

def compile_model(vault,meta,inflow,depth,roughness,steps,dt,rise,walls,series=None,floodplain=None,relief=1.,pockets=()):
    if not (0<=inflow<=1e6 and 0<depth<=100 and .001<=roughness<=1 and
            type(steps)==int and 1<=steps<=10000 and 0<dt<=3600 and 0<=rise<=100 and type(walls)==bool):
        raise ValueError('水力参数超出范围')
    gp=vault.path(meta['files']['model.gpkg'])
    def layer(name):
        with fiona.open(gp,layer=name) as src:return [dict(f.properties) for f in src]
    edges=layer('reaches')
    sections=sorted(layer('sections'),key=lambda r:r['sid'])
    with h5py.File(vault.path(meta['files']['profiles.h5'])) as f:
        x=f['offset_m'][:];z=f['elevation_m'][:]
    if z.shape!=(len(sections),len(x)) or not np.isfinite(z).all() or not np.all(np.diff(x)>0) or x[0]!=0:
        raise ValueError('请修复断面缺测或采样次序')
    if len(sections)*steps>2000000 or z.size>250000:raise ValueError('超出求解容量，请降低采样密度或缩短时段')
    by_up={};groups={};incoming=set()
    for i,e in enumerate(edges):
        if e['up'] in by_up:raise ValueError('分流需指定分配条件，当前只支持汇流')
        by_up[e['up']]=i;incoming.add(e['down']);groups[e['edge']]=[]
    for j,s in enumerate(sections):
        if s['sid']!=j:raise ValueError('断面编号不连续')
        groups[s['edge']].append(j)
    inputs=forcing(edges,incoming,steps,dt,inflow,rise,series)
    offchannel=pocket_inputs(pockets,len(sections))
    partitions=[]
    rows=[f'{steps} {dt} {len(edges)} 2 0.8 4 0.1 23 0']
    boundaries=[];mapping=[];flows=[0.]*len(edges)
    for i,e in enumerate(edges):
        ids=sorted(groups[e['edge']],key=lambda j:sections[j]['chain_m'])
        if len(ids)<2:raise ValueError(f"河段 {e['edge']+1} 断面不足，请减小间距")
        down=by_up.get(e['down'],-1)
        if down!=-1 and down<=i:raise ValueError('河网拓扑次序错误')
        q=inputs[0,i]
        flows[i]+=q
        if down>=0:flows[down]+=flows[i]
        rows.append(f'{down} {len(ids)}')
        for k,j in enumerate(ids):
            a=z[j];bed=float(a.min())
            dx=sections[ids[k+1]]['chain_m']-sections[j]['chain_m'] if k+1<len(ids) else 0.
            # Only a wet geometry check. The native solver determines all initial stages.
            seed=bed+min(depth,.5*(min(a[0],a[-1])-bed)) if not walls else bed+depth
            if seed-bed<=1e-6:raise ValueError(f'断面 {j+1} 未覆盖有效河槽，请加宽断面')
            rows.append(f'{dx} {bed} {roughness} 0 {seed} {flows[i]} {len(x)}')
            rows.extend(f'{s} {h}' for s,h in zip(x,a))
            try:parts=zones(x,a,roughness,floodplain,relief)
            except ValueError as exc:raise ValueError(f'断面 {j+1} {exc}') from exc
            partitions.append(parts)
            rows.append(f'{int(walls)} {len(parts)} '+' '.join(f'{pos} {n}' for pos,n in parts))
            rows.append(f'0 {len(offchannel[j])}')
            rows.extend(offchannel[j])
            mapping.append((i,k,j,e['edge'],sections[j]['chain_m']))
        rows.append('0')
        boundaries.append((q,float(z[ids[-1]].min())+depth))
    for k in range(steps+1):
        rows.extend(f'{inputs[k,i]} {h}' for i,(_,h) in enumerate(boundaries))
    return ('\n'.join(rows)+'\n').encode(),mapping,partitions,inputs

def run(area,version,inflow=10.,depth=1.,roughness=.035,steps=12,dt=.5,rise=.2,walls=False,series=None,floodplain=None,relief=1.,pockets=()):
    vault=Vault(area);v,m=vault.current()
    if not version or version!=v:raise ValueError('请先保存并重开最新空间版本')
    args=dict(inflow=inflow,depth=depth,roughness=roughness,steps=steps,dt=dt,rise=rise,walls=walls,series=series,floodplain=floodplain,relief=relief,pockets=pockets)
    raw,links,parts,inputs=compile_model(vault,m,**args)
    exe=ROOT/'build/dynamic1d.exe'
    mode='river222'
    proc=subprocess.run([exe,mode],input=raw,capture_output=True,timeout=120,creationflags=subprocess.CREATE_NO_WINDOW)
    if proc.returncode:raise ValueError('非恒定流求解失败 '+proc.stderr.decode(errors='replace')[-300:])
    a=np.loadtxt(io.BytesIO(proc.stdout),skiprows=1,ndmin=2)
    if len(a)!=steps*len(links) or not np.isfinite(a).all():raise ValueError('计算结果不完整')
    grid=a.reshape(steps,len(links),-1)
    if not np.array_equal(grid[:,:,1:3],np.tile(np.array(links)[:,:2],(steps,1,1))) or not np.allclose(grid[:,:,0],np.arange(1,steps+1)[:,None]*dt):
        raise ValueError('求解器断面或时间次序不符')
    with staging(vault.root) as base:
        tmp=base/'output';tmp.mkdir()
        (tmp/'model.in').write_bytes(raw)
        (tmp/'result.tsv').write_bytes(proc.stdout)
        report=dict(version=v,source=m['files'],solver=digest(exe),mode=mode,parameters=args,
            sections=len(links),extended=int(a[:,11].sum()),balance_max_m3=float(abs(a[:,7]).max()),
            stage_range_m=[float(a[:,3].min()),float(a[:,3].max())],flow_range_m3s=[float(a[:,4].min()),float(a[:,4].max())])
        report['initialization']='stationary'
        report['reverse_flow']=bool(a[:,4].min()<-1e-8)
        with h5py.File(tmp/'result.h5','w') as f:
            for col,name in enumerate(['branch','cell','sid','edge','chain_m']):f[name]=np.asarray(links)[:,col].astype(float if col==4 else int)
            f['roughness_zones']=np.asarray(parts)
            f['headwater_m3s']=inputs
            f['pond_area_m2']=grid[:,:,14]
            f['time_s']=grid[:,0,0];f['stage_m']=grid[:,:,3];f['flow_m3s']=grid[:,:,4]
        report['hashes']={p.name:digest(p) for p in tmp.iterdir()}
        (tmp/'report.json').write_text(json.dumps(report,indent=2),'utf8')
        dest=vault.root/('run-'+uuid.uuid4().hex[:12])
        with vault.connect() as c:
            c.execute('begin immediate')
            if vault.head(c)!=v:raise ValueError('空间版本已更新，结果作废')
            os.rename(tmp,dest)
    return dest,report
