"""Integration checks against the actual Tk workbench and native tools."""
import hashlib,csv,sys,time,tempfile,math
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'desktop'))
import studio as ui
import engine as E
def digests():
    return {p:hashlib.sha256(p.read_bytes()).hexdigest() for d in ['HMS/H-001','RAS/EX1','GIS/world','DSS/sample7'] for p in (root/'fixtures'/d/'raw').rglob('*') if p.is_file()}
before=digests()
app=ui.Studio()
app.withdraw()
errors=[]
app.report_callback_exception=lambda typ,e,t:errors.append(e)
def check(v,msg):
    if not v:raise AssertionError(msg)
def wait():
    end=time.monotonic()+200
    while app.job and time.monotonic()<end:
        app.update();time.sleep(.015)
    if errors:raise errors.pop()
    check(not app.job,'timeout')
    print(app.status.get(),flush=True)
def mode(s):
    app.mode.set(s);app.set_mode();app.solve();wait()
try:
    with tempfile.TemporaryDirectory() as t:
        d=Path(t);target=d/'试算工程.hcamp'
        app.solve();wait()
        check(len(app.active['rows'])==120,'demo')
        app.page(1);app.add_map(next((root/'fixtures/GIS/world/raw').glob('*.shp')));wait()
        check(len(app.map.layer['features'])==246,'shapes')
        app.map.c.configure(width=700,height=400)
        app.map.c.winfo_width=lambda:700;app.map.c.winfo_height=lambda:400
        app.map.fit();check(len(app.map.c.find_all())==3768,'draw')
        app.map.zoom(250,150,1.3)
        app.inspect(root/'fixtures/HMS/H-001/raw/Tifton_Group12.hms');wait()
        app.layout_map();wait();check(len(app.map.layer['features'])==2,'HMS map')
        ui.mb.askokcancel=lambda *args:True
        app.adopt();check(math.isclose(float(app.params['area'].get()),19.27*2.589988110336,rel_tol=1e-8),'area')
        app.inspect(root/'fixtures/RAS/EX1/raw/EX1.prj');wait()
        app.layout_map();wait();check(len(app.map.layer['features'])==13,'RAS map')
        mode('RAS 恒定流')
        check(len(app.obj['runs'][-1]['data'])==18,'steady')
        app.catalogue(ui.RAINFILE,True);wait()
        app.read();wait()
        check(len(app.active['rows'])==96,'rain')
        rec=app.active
        for v in (6,7):
            name=d/f'降雨{v}.dss'
            args=(rec,name,v,E.RAIN,E.DEFAULTS['start'],'PER-CUM')
            print(E.Job().write(*args))
            try:E.Job().write(*args)
            except ValueError:pass
            else:raise RuntimeError('overwrite')
            check(E.Job().bridge('catalog',name)['version']==v,'DSS version')
            app.catalogue(name);wait();app.read();wait()
            check(len(app.active['rows'])==96,'reopened')
        app.defaults();mode('降雨径流联算')
        check(len(app.obj['runs'][-1]['data'])==8,'coupling')
        mode('EX1 动态试算')
        app.mode.set('Mixed Flow 2.0');app.set_mode();app.solve();app.cancel();wait()
        check('取消' in app.status.get(),'cancel')
        mode('Mixed Flow 2.0')
        check('0.0867507' in app.stats.cget('text'),app.stats.cget('text'))
        app.profile();app.update()
        if errors:raise errors.pop()
        ui.fd.asksaveasfilename=lambda **kw:str(d/'export.csv')
        app.export();check((d/'export.csv').stat().st_size>500,'csv')
        ui.fd.asksaveasfilename=lambda **kw:str(target)
        app.save();app.install(E.project('empty'))
        ui.fd.askopenfilename=lambda **kw:str(target)
        app.open()
        check(len(app.obj['imports'])==2 and len(app.obj['layers'])==3 and len(app.active['rows'])==95,'snapshot')
        check(before==digests(),'original fixture changed')
        print('GUI20 PASS',target.stat().st_size)
finally:app.destroy()
