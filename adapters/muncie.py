from domain.project import ROOT,digest
from adapters.terrain import overview
import h5py,numpy as np,rasterio,fiona,os,tempfile
from scipy.ndimage import gaussian_filter

class Muncie:
    def __init__(self,folder,samples=ROOT/"samples"):
        self.source=samples/'reference.hdf'
        with h5py.File(self.source) as f:
            g=f['Geometry/Cross Sections']
            self.river=f['Geometry/River Centerlines/Polyline Points'][:]
            self.lines=[g['Polyline Points'][k:k+n] for k,n,*_ in g['Polyline Info']]
            self.rs=[a[2].decode() for a in g['Attributes']]
            self.profiles=[g['Station Elevation Values'][k:k+n].astype(float)*.3048 for k,n,*_ in g['Station Elevation Info']]
            self.rough=[g["Manning's n Values"][k:k+n,1].tolist() for k,n,*_ in g["Manning's n Info"]]
            t=f['Results/Unsteady/Output/Output Blocks/Base Output/Unsteady Time Series']
            self.h=t['Cross Sections/Water Surface'][:]*.3048
            self.q=t['Cross Sections/Flow'][:]*.3048**3
            self.times=t['Time'][:]*24
        with rasterio.open(samples/'dem.tif') as r:
            self.crs=r.crs.to_wkt()
            self.bounds=r.bounds
            z=overview(r)
            z=z.filled(float(np.ma.median(z)))
        smooth=gaussian_filter(z,2)
        dy,dx=np.gradient(gaussian_filter(z,1))
        v=np.clip((smooth-920)/65,0,1)
        colors=np.array([[191,217,195],[220,232,202],[240,239,211],[238,225,191],[224,201,165]])
        img=np.stack([np.interp(v,np.linspace(0,1,len(colors)),c) for c in colors.T],2)
        img+=np.clip((dy+dx)*10,-50,32)[:,:,None]
        img-=np.where((smooth%5)<.23,10,0)[:,:,None]
        pixels=np.ascontiguousarray(np.clip(img,0,255),dtype=np.uint8)
        self.rgb=pixels
        self.geo=folder/('cross-'+digest(self.source)[:16]+'.gpkg')
        if not self.geo.exists():
            with tempfile.TemporaryDirectory(dir=folder) as tmp:
                path=folder.__class__(tmp)/'geometry.gpkg'
                with fiona.open(path,'w',driver='GPKG',layer='cross_sections',crs_wkt=self.crs,schema={'geometry':'LineString','properties':{'station':'str'}},SPATIAL_INDEX='YES') as dst:
                    dst.writerecords(dict(geometry=dict(type='LineString',coordinates=line.tolist()),properties={'station':rs}) for line,rs in zip(self.lines,self.rs))
                os.link(path,self.geo)
    def uid(self,i):return 'White/Muncie/'+self.rs[i]



