import sys,json
from hec.heclib.dss import HecDss
from jarray import array
from java.lang import String
d=HecDss.open(sys.argv[1])
try:
    t=d.get(sys.argv[2])
    if len(sys.argv)>4:
        m=json.load(open(sys.argv[4]))
        assert t.numberValues==len(m['quality'])
        t.quality=array(m['quality'],'i')
        t.timeZoneID=m['time_zone']
        d.put(t)
    else:
        json.dump(dict(quality=list(t.quality or []),time_zone=t.timeZoneID,units=t.units,count=t.numberValues,interval=t.interval,kind=t.type),open(sys.argv[3],'w'))
finally:
    d.done()
