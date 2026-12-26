"""Regression against packaged references, editor, native solver and DSS worker."""
import sys,tempfile,copy
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'desktop'))
import studio as ui, engine as E, compound as C
app=ui.Studio();app.withdraw()
def require(ok):
    if not ok:raise RuntimeError('M21 regression failed')
try:
    job=E.Job()
    for model in C.read_ras(root/'fixtures/RAS/EX1/raw/EX1.g01').values():C.encode(model)
    w=ui.editor.open_model(app)
    next(b for b in w.winfo_children()[0].winfo_children() if b.winfo_class()=='TButton' and b.cget('text')=='应用到工程').invoke()
    o=app.sync();require(o['mode']==C.CUSTOM)
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/'分区.hcamp';E.save(path,o,True)
        require(len(job.calculate(E.open_project(path)))==10)
        bad=copy.deepcopy(o['compound']);bad['rating'].reverse()
        try:C.encode(bad)
        except ValueError:pass
        else:raise RuntimeError('reversed rating accepted')
        layer=ui.load_shape(next((root/'fixtures/GIS/world/raw').glob('*.shp')))
        app.map.c.winfo_width=lambda:700;app.map.c.winfo_height=lambda:400
        app.map.show(layer);app.map.search.set('China');app.map.locate();require(app.map.active)
        for mode,slug in C.CASES.items():
            o['mode']=mode;o['params']['steps']='30'
            series=job.calculate(o);rows=[r for s in series[::2] for r in s['rows']]
            require(len(series)==354 and len(rows)==17877)
            err=[abs(float(r['stage_m'])-float(r['ras_stage_m'])) for r in rows]
            require(sum(err)/len(err)<.048 and max(err)<.62 and max(abs(float(r['balance_m3'])) for r in rows)<1e-4)
            if slug=='mixed':require(any(int(r['retries']) for r in rows))
            print(slug,len(rows),sum(err)/len(err),max(err),flush=True)
        src=ui.RAINFILE
        for v in (6,7):
            dest=Path(tmp)/f'批量{v}.dss'
            d=job.transfer(src,[E.RAIN,E.RAIN.replace('GLENFIR','WALNUT'),E.RAIN],E.DEFAULTS['start'],E.DEFAULTS['end'],v,dest)
            require(len(d['records'])==2 and d['version']==v)
            src=dest
    print('M21 PASS')
finally:app.destroy()
