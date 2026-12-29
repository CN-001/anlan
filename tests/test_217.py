import unittest,tempfile,subprocess,sys,sqlite3,json
from pathlib import Path
from application.legacy import migrate,restore
from application.studio_store import open_studio
from application.vault import Vault
from application.session import open_project
from domain.project import ROOT,digest
from adapters.terrain import overview,tiles
from adapters.exchange217 import patch_copy
import numpy as np,rasterio

class M217(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.d=Path(t.name)
    def test_kill_inside_commit(self):
        v=Vault(self.d);f=self.d/'src';f.write_bytes(b'one')
        v.publish(None,{},dict(data=f))
        f.write_bytes(b'two')
        code="from application.vault import Vault;import os,sys;v=Vault(sys.argv[1]);v.publish(1,{},dict(data=v.root/'src'),lambda:os._exit(47))"
        r=subprocess.run([sys.executable,'-c',code,str(self.d)],cwd=ROOT)
        self.assertEqual(r.returncode,47)
        self.assertEqual(Vault(self.d).current()[0],1)
    def test_conflict_branch_corruption(self):
        v=Vault(self.d);f=self.d/'src'
        def write(x,parent):
            f.write_text(x);return v.publish(parent,{},dict(data=f))
        write('one',None);write('two',1)
        with self.assertRaises(RuntimeError):write('stale',1)
        v.rollback(2,1)
        i,m=write('branch',1)
        v.path(m['files']['data']).write_bytes(b'broken')
        self.assertEqual(v.current()[0],1)
        v.rollback(1,2)
        self.assertEqual(v.current()[0],2)
    def test_legacy(self):
        paths=list((ROOT/'samples/legacy').glob('*.hcamp'))
        self.assertEqual(len(paths),2)
        for src in paths:
            folder=self.d/src.stem
            before=digest(src);_,m=migrate(src,folder)
            self.assertEqual(m['spatial_features'],2)
            restored=self.d/src.name
            restore(folder,restored)
            self.assertEqual(before,digest(restored));self.assertEqual(before,digest(src))
            with self.assertRaises(FileExistsError):restore(folder,restored)
    def test_v2(self):
        m,p=open_project(self.d/'workspace')
        uid=m.uid(30);p.save(uid,[.04,.03,.05]);old=digest(p.db)
        _,q=open_studio(self.d)
        self.assertEqual(q.load(uid,None),[.04,.03,.05])
        q.save(uid,[.01,.02,.03])
        _,s=open_studio(self.d)
        self.assertEqual(s.aliases,q.aliases)
        self.assertEqual(s.load(uid,None),[.01,.02,.03])
        self.assertEqual(old,digest(p.db))
    def test_tiles(self):
        with rasterio.open(ROOT/'samples/dem.tif') as r:
            data=overview(r);other=r.read(1,out_shape=data.shape,masked=True)
            np.testing.assert_array_equal(data.filled(0),other.filled(0))
            np.testing.assert_array_equal(np.ma.getmaskarray(data),np.ma.getmaskarray(other))
            self.assertEqual(sum(t.size for _,t in tiles(r)),r.height*r.width)
    def test_safe_copy(self):
        src=self.d/'in';src.mkdir();f=src/'one.hms'
        f.write_bytes(b'Project: test\r\nunknown=\xff\r\n')
        patch_copy(f,self.d/'out','Copy')
        self.assertEqual((self.d/'out'/f.name).read_bytes(),b'Project: Copy\r\nunknown=\xff\r\n')
        with self.assertRaises(ValueError):patch_copy(f,src/'sub','Copy')

