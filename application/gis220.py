"""Metric C++ network, PROJ coordinates, GDAL block reads, versioned spatial release."""
from pathlib import Path
import os,subprocess,json,math
import numpy as np,h5py,rasterio,fiona
from rasterio.warp import transform
from rasterio.merge import merge
from contextlib import ExitStack
from domain.project import ROOT,digest
from application.vault import Vault,staging

BAXTER=Path(os.getenv('HYDRO_RAS_SAMPLES',''))
def convert(points,source,target):
    xy=np.asarray(points,dtype=float)
    if xy.ndim!=2 or xy.shape[1]!=2 or not np.isfinite(xy).all():raise ValueError('无效坐标')
    out=np.array(transform(source,target,*xy.T)).T
    if not np.isfinite(out).all():raise ValueError('坐标超出转换范围')
    return out

def model(src):
    with h5py.File(src) as f:
        g=f['Geometry/River Centerlines']
        if any(n!=1 for _,_,_,n in g['Polyline Info']):raise ValueError('多部件河段需要拆分')
        lines=[]
        for i,n,*_ in g['Polyline Info']:
            a=g['Polyline Points'][i:i+n].astype(float)
            lines.append(a[np.r_[True,np.any(np.diff(a,axis=0)!=0,axis=1)]])
        return lines

def network(lines,unit,spacing,width,snap):
    args=[f'{len(lines)} {snap} {spacing} {width}']
    for line in lines:
        args.append(str(len(line)))
        args.extend(f'{x} {y}' for x,y in np.asarray(line)*unit)
    r=subprocess.run([ROOT/'build/network220.exe'],input=('\n'.join(args)+'\n').encode(),capture_output=True,timeout=40,creationflags=subprocess.CREATE_NO_WINDOW)
    if r.returncode:raise ValueError('河网检查未通过  '+r.stderr.decode(errors='replace'))
    edges=[];cuts=[]
    for row in r.stdout.splitlines():
        key,i,*fields=row.split()
        if key==b'E':edges.append((int(i),int(fields[0]),int(fields[1]),float(fields[2])))
        else:cuts.append((int(i),float(fields[0]),np.array(fields[1:],float).reshape(2,2)/unit))
    return edges,cuts

class Terrain:
    def __init__(self,paths,zscale):
        self.files=list(map(Path,paths));self.zscale=zscale
        if not self.files or not math.isfinite(zscale) or zscale<=0:raise ValueError('需指定地形和高程单位')
        with rasterio.open(self.files[0]) as f:
            self.crs=f.crs
            if not self.crs or not self.crs.is_projected:raise ValueError('地形需使用有单位的投影坐标系')
            self.unit=self.crs.linear_units_factor[1]
        self.bounds=[math.inf,math.inf,-math.inf,-math.inf]
        for p in self.files:
            with rasterio.open(p) as f:
                if f.crs!=self.crs or f.transform.b or f.transform.d or f.transform.e>=0 or f.transform.a<=0:raise ValueError('地形坐标系不一致或存在旋转')
                self.bounds=[fn(v,u) for fn,v,u in zip([min,min,max,max],self.bounds,f.bounds)]
        self.hashes=[digest(p) for p in self.files]
    def overview(self):
        x,y,u,v=self.bounds;res=max(u-x,v-y)/1600
        with ExitStack() as stack:
            sources=[stack.enter_context(rasterio.open(f)) for f in self.files]
            z,_=merge(sources,res=res,indexes=[1],nodata=np.nan,dtype='float32')
        return z[0]
    def heights(self,points):
        x,y=np.asarray(points).T;z=np.full(len(x),np.nan)
        for file in self.files:
            with rasterio.open(file) as f:
                col,row=(~f.transform) @ (x,y)
                valid=np.flatnonzero((col>=0)&(row>=0)&(col<f.width)&(row<f.height)&np.isnan(z))
                if not len(valid):continue
                r=row[valid].astype(int);c=col[valid].astype(int);h,w=f.block_shapes[0]
                blocks=(r//h)*((f.width+w-1)//w)+c//w
                order=np.argsort(blocks)
                for ix in np.split(order,np.where(np.diff(blocks[order]))[0]+1):
                    y0=r[ix[0]]//h*h;x0=c[ix[0]]//w*w
                    data=f.read(1,window=((y0,min(y0+h,f.height)),(x0,min(x0+w,f.width))),masked=True)
                    raw=data[r[ix]-y0,c[ix]-x0].astype(float).filled(np.nan)
                    z[valid[ix]]=(raw*f.scales[0]+f.offsets[0])*self.zscale
        return z
    def extract(self,lines,spacing=250,width=300,sample=5,snap=1):
        if not 0<sample<=width or width/sample>20000:raise ValueError('采样间隔无效')
        edges,cuts=network(lines,self.unit,spacing,width,snap)
        if not cuts:raise ValueError("未生成断面，请缩短间距")
        distance=np.linspace(0,width,math.ceil(width/sample)+1)
        if len(cuts)*len(distance)>3000000:raise ValueError('采样总数超过上限，请分批提取')
        pts=np.array([a+(b-a)*(distance/width)[:,None] for _,_,(a,b) in cuts])
        z=self.heights(pts.reshape(-1,2)).reshape(pts.shape[:2])
        return edges,cuts,distance,z
    def publish(self,root,expected,lines,config,result):
        if self.hashes!=[digest(p) for p in self.files]:raise ValueError('地形已变更')
        edges,cuts,distance,z=result
        lines=[np.array(line,dtype=float,copy=True) for line in lines]
        nodes={}
        for i,a,b,_ in sorted(edges):
            for j,key in [(0,a),(-1,b)]:
                lines[i][j]=nodes.setdefault(key,lines[i][j].copy())
        vault=Vault(root)
        with staging(vault.root) as tmp:
            db=tmp/'model.gpkg';prof=tmp/'profiles.h5'
            for layer,props,records in [
                ('reaches',dict(edge='int',up='int',down='int',length_m='float'),[(lines[i],dict(edge=i,up=a,down=b,length_m=length)) for i,a,b,length in edges]),
                ('sections',dict(sid='int',edge='int',chain_m='float',complete='int'),[(xy,dict(sid=j,edge=i,chain_m=c,complete=int(np.isfinite(z[j]).all()))) for j,(i,c,xy) in enumerate(cuts)])]:
                with fiona.open(db,'w',driver='GPKG',layer=layer,crs_wkt=self.crs.to_wkt(),schema=dict(geometry='LineString',properties=props),SPATIAL_INDEX='YES') as dst:
                    dst.writerecords(dict(geometry=dict(type='LineString',coordinates=xy.tolist()),properties=a) for xy,a in records)
                with fiona.open(db,layer=layer) as src:
                    if len(src)!=len(records) or any(not np.allclose(f.geometry.coordinates,r[0],rtol=0,atol=1e-8) for f,r in zip(src,records)):raise ValueError('几何回读失败')
            with h5py.File(prof,'w') as f:
                f['offset_m']=distance;f.create_dataset('elevation_m',data=z,compression='gzip',fletcher32=True)
            with h5py.File(prof) as f:
                if not np.array_equal(f['elevation_m'][:],z,equal_nan=True):raise ValueError('高程校验失败')
            return vault.publish(expected,dict(kind='network',schema=220,crs=self.crs.to_wkt(),terrain=self.hashes,vertical_factor=self.zscale,config=config),{'model.gpkg':db,'profiles.h5':prof})


def import_lines(path,layer,target):
    lines=[]
    with fiona.open(path,layer=layer) as src:
        if not src.crs:raise ValueError('未定义源坐标系')
        for f in src:
            g=f.geometry
            if g is None or g.type not in ('LineString','MultiLineString'):raise ValueError('请选择非空线图层')
            parts=[g.coordinates] if g.type=='LineString' else g.coordinates
            for part in parts:
                if len(part)<2:raise ValueError('河段至少需要两个顶点')
                xy=convert(np.asarray(part)[:,:2],src.crs,target)
                clean=xy[np.r_[True,np.any(np.diff(xy,axis=0)!=0,axis=1)]]
                if len(clean)<2:raise ValueError('零长度河段')
                lines.append(clean)
    if not lines:raise ValueError('空图层')
    return lines
