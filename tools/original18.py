"""Opt-in local original engines, run from the repository root on Windows."""
from pathlib import Path
import sys,shutil,subprocess,site,tempfile,zipfile,os,json
site.addsitedir(str(Path('build/hdf').resolve()))
import win32com.client as com
def ras(project):
    r=com.DispatchEx('RAS5x.HECRASController')
    try:
        r.Project_Open(str(project))
        ok,_,messages,_=r.Compute_CurrentPlan(None,None,True)
        print(r.HECRASVersion(),messages,flush=True)
        if not ok or 'Computations Completed' not in messages:raise RuntimeError(messages)
    finally:r.QuitRas()
def exchange(folder):
    paths=['//REACH-2/FLOW-COMBINE//5MIN/RUN:CURRENT/','//REACH-2/FLOW//5MIN/RUN:CURRENT/']
    plan=folder/'records.tsv'
    for version in (7,6):
        ts='Current.dss' if version==7 else 'round7.dss'
        pd='castro.dss' if version==7 else ts
        lines=[f'paired\t{pd}\t//TABLE 1/STORAGE-FLOW///TABLE/']
        lines.extend(f'regular\t{ts}\t{path}\t1973-01-16T03:00\t1973-01-16T12:55' for path in paths)
        plan.write_text('\n'.join(lines))
        output=folder/f'round{version}.dss'
        result=subprocess.check_output([sys.executable,'tools/dss_convert.py',plan,str(version),output])
        if len(json.loads(result)['records'])!=3:raise RuntimeError('exchange')
        print('DSS verified',version)
def main(home):
    dest=Path('build/M20' if '--m20' in sys.argv else 'build/M19' if '--m19' in sys.argv else 'build/M18')
    dest.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as t:
        tmp=Path(t)
        for f in Path('fixtures/RAS/EX1/raw').iterdir():
            (tmp/f.name).write_bytes(f.read_bytes().replace(b'\r\n',b'\n').replace(b'\n',b'\r\n'))
        mixed=shutil.copytree(home/'Example Projects/1D Unsteady Flow Hydraulics/Mixed Flow Regime',tmp/'mixed',ignore=shutil.ignore_patterns('*.p02.hdf','*.O02'))
        ras(tmp/'EX1.prj')
        ras(mixed/'MixedFlow.prj')
        from ras18 import benchmark
        benchmark(tmp/'EX1.p01.hdf',mixed/'MixedFlow.p02.hdf',dest)
        with zipfile.ZipFile(home/'samples.zip') as z:
            z.extractall(tmp,[n for n in z.namelist() if n.startswith('castro/') and n.lower()!='castro/current.dss'])
        folder=tmp/'castro'
        script=tmp/'run.py'
        script.write_text(f'from hms.model.JythonHms import *\nOpenProject("castro",r"{folder}")\nCompute("Current")\nExit(0)\n','ascii')
        log=subprocess.run([str(home/'HEC-HMS.cmd'),'-s',str(script)],cwd=home,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=300)
        (dest/'HMS.log').write_bytes(log.stdout)
        log.check_returncode()
        if not (folder/'Current.dss').exists():raise RuntimeError('HMS result missing')
        subprocess.run([sys.executable,'tools/castro18.py',folder,dest],check=True)
        exchange(folder)
    subprocess.run([sys.executable,'tools/arc18.py',sys.argv[2],dest],check=True)
if __name__=='__main__':main(Path(sys.argv[1]).resolve())

