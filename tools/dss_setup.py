"""Install only the required native API and legacy extension in project-local directories."""
import sys,subprocess,hashlib,zipfile
from pathlib import Path
root=Path(__file__).resolve().parents[1]
cache=root/'build/deps'
cache.mkdir(parents=True,exist_ok=True)
if sys.version_info[:2]!=(3,9) or sys.maxsize<2**32:
    sys.exit("Use 64-bit Python 3.9 for the DSS6 worker.")
lock=root/'tools/dss.lock'
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def locate():
    return {digest(p):p for p in cache.glob('*.whl')}
packages={x.split(':')[-1]:x.split('==')[0] for x in lock.read_text().splitlines() if x}
found=locate()
if not packages.keys()<=found.keys():
    subprocess.run([sys.executable,'-m','pip','download','--no-deps','--require-hashes','--only-binary=:all:','-r',str(lock),'-d',str(cache)],check=True)
    found=locate()
for sha,name in packages.items():
    with zipfile.ZipFile(found[sha]) as z:
        z.extractall(root/'build'/('vendor' if name=='hecdss' else 'legacy'))
print('DSS dependencies verified and unpacked')
