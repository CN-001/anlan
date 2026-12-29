"""RAS HDF levee limits for the active conveyance calculation only."""
import numpy as np

def levee_limits(row,points,scale):
    sides=[]
    for label,default in [('Left',points[0,0]),('Right',points[-1,0])]:
        x=float(row[label+' Levee Sta']);z=float(row[label+' Levee Elev'])
        if np.isnan(x) and np.isnan(z):sides.append((default,-1e6,0));continue
        if not np.isfinite([x,z]).all() or not points[0,0]<=x*scale<=points[-1,0]:
            raise ValueError('堤防位置或高程无效')
        sides.append((x*scale,z*scale,0))
    if sides[0][0]>=sides[1][0]:raise ValueError('左右堤防次序错误')
    return [] if all(s[1]==-1e6 for s in sides) else [0,*sides[0],*sides[1]]
