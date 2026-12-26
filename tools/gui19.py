"""Desktop smoke test, uses real Tk event loop and native processes."""
import sys,time,tempfile,csv
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'desktop'))
import workbench as w
errors=[]
w.messagebox.showerror=lambda *args:errors.append(args)
app=w.Workbench()
app.withdraw()
def pump():
    end=time.monotonic()+90
    while app.proc and time.monotonic()<end:
        app.update()
        time.sleep(.03)
    if app.proc or errors:raise RuntimeError(errors)
try:
    app.run();pump()
    assert len(app.results)==1200
    app.pick.current(6);app.variable.set('流量 (m³/s)');app.show()
    assert len(app.gridview.get_children())==120 and len(app.chart.find_all())>10
    with tempfile.TemporaryDirectory() as t:
        p=Path(t)/'水位.csv';app.write_csv(p)
        with p.open(encoding='utf-8-sig') as f:assert len(list(csv.DictReader(f)))==1200
        try:app.write_csv(p)
        except FileExistsError:pass
        else:raise RuntimeError('overwrite')
    app.load(w.EX1);app.run();pump()
    assert len(app.results)==1200
    if w.MIXED.exists():
        app.load(w.MIXED);app.run();app.cancel();pump()
        assert not app.results
        app.run();pump()
        assert len(app.results)==14535
        app.variable.set('水位 (m)');app.show()
        if w.MIXED.with_name('wave.csv').exists():
            assert '0.10671' in app.stats.cget('text'),app.stats.cget('text')
            app.pick.current(20);app.show()
            a=app.series[app.selected.get()][49]
            assert abs(float(a['stage_m'])-float(a['ras_stage_m']))<.001
    for p in [w.ROOT/'fixtures/DSS/sample7/raw/sample7.dss',w.ROOT/'build/M19/test6.dss']:
        if p.exists():
            w.filedialog.askopenfilename=lambda **kw:str(p)
            app.catalog();pump()
            assert '条记录' in app.status.get()
            print(app.status.get())
    print('GUI PASS')
finally:app.close_app()
