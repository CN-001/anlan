"""Stage table input shared by desktop and independent geometry audits."""
import math
def table_input(sections,bases,step,rows):
    if not 1<=rows<=100000 or not math.isfinite(step) or step<=0 or len(bases)!=len(sections):
        raise ValueError('请核对表格行数、起始水位和正步长')
    data=[[rows,step,len(sections)]]
    for r,base in zip(sections,bases):
        pts=r['points'];zones=r['zones'];limits=r.get('limits',[])
        if limits and len(limits)!=7:raise ValueError('无效流区需填写七项')
        data.append([base,len(pts),*(v for pair in pts for v in pair),int(r['walls']),len(zones),
                     *(v for pair in zones for v in pair),int(bool(limits)),*limits])
    return '\n'.join(' '.join(map(str,row)) for row in data)+'\n'
def connected(r,h):
    """Equilibrium survey envelope, never add a dynamic pond twice."""
    pts=r['points'][:];zones=r['zones'][:]
    for crest,coef,side in r.get('ponds',[]):
        if h<=crest:continue
        def crest_wall(point):
            x,z=point
            return [[x,crest],[x,z]] if crest>z else []
        if side[-1]==pts[0]:
            pts=side+crest_wall(pts[0])+pts[1:];zones[0]=[pts[0][0],zones[0][1]]
        elif side[0]==pts[-1]:pts=pts+crest_wall(pts[-1])+side[1:]
        else:raise ValueError('堤后测点未与主断面端点接合，无法生成连通表')
    if r.get('survey_zones'):
        lo,hi=pts[0][0],pts[-1][0]
        source=r['survey_zones']
        zones=[[lo,next(n for x,n in reversed(source) if x<=lo)]]+[[x,n] for x,n in source if lo<x<hi]
    return dict(r,points=pts,zones=zones)

def equilibrium(r,stages):
    from engine import Job,BUILD,tsv
    # Group by overtopped crests, avoid copying a large survey per level.
    result=[]
    import itertools
    for _,group in itertools.groupby(stages,key=lambda h:tuple(h>p[0] for p in r.get('ponds',[]))):
        levels=list(group);shape=connected(r,levels[0])
        for i in range(0,len(levels),32):
            chunk=levels[i:i+32]
            data=table_input([shape]*len(chunk),chunk,1,1)
            result.extend(tsv(Job().call(BUILD/'dynamic1d.exe','htab26',data=data)))
    return result


