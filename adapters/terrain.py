"""Bounded raster reads for overview rendering and full resolution analysis."""
from rasterio.windows import Window
import numpy as np

def tiles(src,edge=512):
    if edge<=0:raise ValueError('无效分块尺寸')
    for y in range(0,src.height,edge):
        for x in range(0,src.width,edge):
            w=Window(x,y,min(edge,src.width-x),min(edge,src.height-y))
            yield w,src.read(1,window=w,masked=True)

def overview(src,shape=(1512,2630),edge=256):
    height,width=shape
    sx=src.width/width;sy=src.height/height
    out=np.ma.masked_all(shape,dtype=np.float32)
    for y in range(0,height,edge):
        for x in range(0,width,edge):
            h,w=min(height-y,edge),min(width-x,edge)
            window=Window(x*sx,y*sy,w*sx,h*sy)
            out[y:y+h,x:x+w]=src.read(1,window=window,out_shape=(h,w),masked=True)
    return out
