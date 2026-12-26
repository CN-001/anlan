"""Assemble the local Windows desktop kit from explicitly named runtime components."""
from pathlib import Path
import shutil,sys,subprocess,zipfile
root=Path(__file__).resolve().parents[1]
out=Path(sys.argv[1]).resolve()
out.mkdir(parents=True,exist_ok=False)
runtime=out/'runtime';runtime.mkdir()
python=Path(sys.base_prefix)
def tree(src,dest):
    shutil.copytree(src,dest,ignore=shutil.ignore_patterns('site-packages','__pycache__','*.pyc','*.whl','test','tests','idlelib','ensurepip'))
for name in ('python.exe','pythonw.exe','python3.dll','python39.dll','vcruntime140.dll','vcruntime140_1.dll','LICENSE.txt'):
    shutil.copy2(python/name,runtime/name)
for name in ('DLLs','Lib','tcl'):tree(python/name,runtime/name)
for name in ('build/legacy','examples/M19','fixtures/RAS/EX1/raw','fixtures/HMS/H-001/raw','fixtures/GIS/world/raw','fixtures/DSS/sample7/raw'):
    tree(root/name,out/name)
for name in ('HydroCampus.cmd','desktop/studio.py','desktop/engine.py','desktop/ex1.py','desktop/mapview.py',
             'desktop/compound.py','desktop/editor.py','tools/dss_convert.py','tools/gui21.py','docs/M2.1.md',
             'build/M21/mixed.csv','build/M21/subcritical.csv','build/M21/mixed.in','build/M21/subcritical.in',
             'tools/dss_bridge.py','tools/runoff_dss.py','tools/gui20.py','build/dynamic1d.exe','build/hydro.exe',
             'build/M20/box.in','build/M20/wave.csv','docs/M2.0.md'):
    (out/name).parent.mkdir(parents=True,exist_ok=True)
    shutil.copy2(root/name,out/name)
for f in ('vcruntime140.dll','vcruntime140_1.dll'):shutil.copy2(runtime/f,out/'build'/f)
subprocess.run([runtime/'python.exe','tools/gui20.py'],cwd=out,check=True,timeout=420)
subprocess.run([runtime/'python.exe','tools/gui21.py'],cwd=out,check=True,timeout=420)
with zipfile.ZipFile(out.with_suffix('.zip'),'x',compression=zipfile.ZIP_DEFLATED,compresslevel=4) as archive:
    for f in out.rglob('*'):
        if f.is_file() and '__pycache__' not in f.parts:archive.write(f,f.relative_to(out.parent))
print('Portable PASS',out)
