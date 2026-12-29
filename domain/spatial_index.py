"""Stable layer identities with a disposable bounding volume hierarchy for map selection."""
import uuid,math
def register(layers):
    seen=set()
    for layer in layers:
        if not layer.get('id') or layer['id'] in seen:layer['id']=uuid.uuid4().hex
        seen.add(layer['id']);layer.setdefault('visible',True)
class Index:
    def __init__(self,layer):
        records=[]
        for i,parts in enumerate(layer['features']):
            pts=[p for part in parts for p in part]
            if not pts:continue
            x,y=zip(*pts)
            box=(min(x),max(x),min(y),max(y))
            if not all(map(math.isfinite,box)):raise ValueError('要素坐标非有限')
            records.append((*box,i))
        def build(items):
            extent=tuple(fn(p[k] for p in items) for k,fn in enumerate((min,max,min,max)))
            if len(items)<=16:return extent,items,None
            axis=0 if extent[1]-extent[0]>=extent[3]-extent[2] else 2
            items.sort(key=lambda p:p[axis]+p[axis+1])
            half=len(items)//2
            return extent,build(items[:half]),build(items[half:])
        self.root=build(records) if records else None
    def query(self,x,y,r):
        def hit(b):return b[0]<=x+r and b[1]>=x-r and b[2]<=y+r and b[3]>=y-r
        pending=[self.root] if self.root else [];out=[]
        while pending:
            box,a,b=pending.pop()
            if not hit(box):continue
            if b is None:out.extend(p[4] for p in a if hit(p))
            else:pending.extend((a,b))
        return sorted(out,reverse=True)
    def close(self):self.root=None
def closest(layer,index,x,y,r):
    def distance(a,b):
        u,v=b[0]-a[0],b[1]-a[1]
        t=min(1,max(0,((x-a[0])*u+(y-a[1])*v)/((u*u+v*v) or 1)))
        return math.hypot(x-a[0]-t*u,y-a[1]-t*v)
    best=None
    for i in index.query(x,y,r):
        for part in layer['features'][i]:
            for a,b in zip(part,part[1:] or part):
                d=distance(a,b)
                if d<=r and (best is None or d<best[0]):best=(d,i)
    return best[1] if best else None

