import sys,datetime as dt,subprocess,csv,io,math
from pathlib import Path
from dss_convert import paired,read,lib
folder=Path(sys.argv[1])
with lib.Open(str(folder/'castro.dss')) as db:
 x,y,_,units=paired(db,'//TABLE 1/STORAGE-FLOW///TABLE/')
 print(units,x[:5],y[0,:5],x[-1],y[0,-1])
with lib.Open(str(folder/'Current.dss')) as db:
 def series(key):
    r=read(db,'//REACH-2/'+key+'//5MIN/RUN:CURRENT/',dt.datetime(1973,1,16,3),dt.datetime(1973,1,16,12,55))
    if r['units']!='CFS' or len(r['values'])!=120:raise ValueError(key)
    print(r['version'],r['units'],r['values'][:4],max(r['values']))
    return r['values']
 q=series('FLOW-COMBINE')
 ref=series('FLOW')
from bisect import bisect_left
factor=.3048**3
if units[:2]!=['ACRE-FT','CFS'] or len(y)!=1:raise ValueError('rating units')
rating=y[0]
j=bisect_left(rating,q[0])
if not 0<j<len(x):raise ValueError('initial discharge')
storage=(x[j-1]+(x[j]-x[j-1])*(q[0]-rating[j-1])/(rating[j]-rating[j-1]))*43560*factor/4
table='\n'.join(f'{i} {float(s)*43560*factor/4} {float(v)*factor}' for i,(s,v) in enumerate(zip(x,rating)))
a=[u*factor for u in q]
for step in range(4):
    data=f'{len(a)-1} 300 {len(x)}\n{table}\n{storage} '+' '.join(map(str,a))
    line=subprocess.check_output(['build/dynamic1d.exe','pool'],input=data,text=True)
    a=[a[0]]+[float(row['flow_m3s']) for row in csv.DictReader(io.StringIO(line),delimiter='\t')]
errors=[v-r*factor for v,r in zip(a[1:],ref[1:])]
print('count MAE max peak reference',len(errors),sum(map(abs,errors))/len(errors),max(map(abs,errors)),max(a),max(ref)*factor)
with (Path(sys.argv[2] if len(sys.argv)>2 else 'build/M18')/'castro.csv').open('w',newline='') as f:
    w=csv.writer(f);w.writerow(['seconds','input_m3s','model_m3s','HMS_m3s'])
    for i,v in enumerate(a):w.writerow([300*i,q[i]*factor,v,ref[i]*factor])


if len(errors)!=119 or max(map(abs,errors))>1e-6:raise RuntimeError('Castro residual')
