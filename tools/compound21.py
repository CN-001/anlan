"""Analytic two-zone uniform flow, roughness split inside an unsplit flat bed."""
import sys,math
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'desktop'))
import compound as C,engine as E
q=math.sqrt(.001)*(8*(8/6)**(2/3)/.025+12*(12/8)**(2/3)/.05)
model=C.example()
for i,r in enumerate(model['sections']):
    z=.1*(4-i)
    r.update(dx=100 if i<4 else 0,h=z+2,q=q,points=[[0,z+4],[0,z],[10,z],[10,z+4]],zones=[[0,.025],[4,.05]])
model.update(bc=[[q,2]]*11,rating=[])
job=E.Job()
def solve():
    return E.tsv(job.call(E.BUILD/'dynamic1d.exe','box21',data=C.encode(model)))
rows=solve()
if len(rows)!=50 or any(abs(float(r['stage_m'])-2-.1*(4-int(r['cell'])))>1e-7 or abs(float(r['Q_m3s'])-q)>1e-6 for r in rows):
    raise RuntimeError(rows[-1])
model['bc'][-1]=[q,5]
try:solve()
except ValueError as err:print('Rejected overtop:',err)
else:raise RuntimeError('overtop accepted without walls')
print('Uniform PASS',q)
