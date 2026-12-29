"""Translate named, irregular forcing curves to checked native records."""
import hashlib,math

def bind(text,meta,source):
    rows=[]
    order=meta['order']
    sizes={i:sum(1 for r in meta['terrain28']['traces'] if r[0]==i) for i in order}
    end=meta['dt']*(len(meta['bc'])-1)
    for line_no,line in enumerate(source.splitlines(),1):
        if not line.strip():continue
        try:
            fields=line.split()
            reach,section=map(int,fields[:2])
            kind={'流量':0,'侧堰':1,'孔口':2}[fields[2]]
            crest,coefficient=map(float,fields[3:5])
            pts=[tuple(map(float,item.split('='))) for item in fields[5:]]
            if not 1<=section<sizes[reach]:raise ValueError('选择断面至下一个断面之间的单元')
            if kind and coefficient<=0:raise ValueError('结构综合系数必须为正')
            if kind and meta['terrain28']['steady']:raise ValueError('水位控制结构请使用给定初始水面')
            if not all(math.isfinite(v) for v in [crest,coefficient,*[v for p in pts for v in p]]):raise ValueError('数据必须有限')
            if len(pts)<2 or any(len(p)!=2 for p in pts) or pts[0][0]!=0 or pts[-1][0]<end or any(a[0]>=b[0] for a,b in zip(pts,pts[1:])):
                raise ValueError('时间从零起，严格递增并覆盖全过程')
            row=[order.index(reach),section-1,kind,crest,coefficient,len(pts),*(v for p in pts for v in p)]
            rows.append(' '.join(map(str,row)))
        except (ValueError,KeyError,IndexError) as exc:
            raise ValueError(f'侧向边界第 {line_no} 行格式或编号不符，{exc}') from exc
    if not rows:return text,meta
    lines=text.splitlines()
    lines[-len(meta['bc']):-len(meta['bc'])]=[str(len(rows)),*rows]
    payload='\n'.join(lines)+'\n'
    return payload,dict(meta,controls210=source,hash=hashlib.sha256(payload.encode()).hexdigest())


