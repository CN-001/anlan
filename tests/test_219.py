import unittest,tempfile,json,time
from pathlib import Path
from unittest.mock import patch
from application.vault import Vault
from application.corridor import decode
from application.native_results import results
from adapters.dss218 import package,reopen
from domain.project import ROOT
import numpy as np

class Transfer219(unittest.TestCase):
    def test_denied_no_retry(self):
        with tempfile.TemporaryDirectory() as td:
            v=Vault(td);started=time.monotonic()
            with patch.object(Path,'mkdir',side_effect=PermissionError('denied')) as mkdir:
                with self.assertRaises(PermissionError):v.publish(None,{}, {})
                self.assertEqual(mkdir.call_count,1)
            self.assertLess(time.monotonic()-started,2);self.assertEqual(v.current(),(None,None))
    def test_malformed(self):
        with self.assertRaises(ValueError):decode(b'header\n1 2 3\n')
    def test_results(self):
        for name,shape in [('Muncie',(289,61)),('Castro',(120,))]:
            r=results(name)
            self.assertIsNotNone(r)
            a=r['original']['baseline']['flow_m3s'];b=r['original']['modified']['flow_m3s']
            self.assertEqual(shape,a.shape);self.assertGreater(float(np.max(abs(a-b))),0)
    def test_dss7(self):
        with tempfile.TemporaryDirectory() as td:
            d=Path(td)/'test'
            meta=dict(time_zone='UTC',quality=[1,2,3],notes=['alpha','','last'])
            r=package(d,7,'/A/B/FLOW//5MIN/TEST/','2026-01-01T01:00',5,'CMS','INST-VAL',[2.,3.,4.],meta)
            self.assertIn('quality',r['native_fields']);self.assertEqual(reopen(d)[1],meta)
    def test_legacy_change(self):
        from application.legacy import migrate
        from application.legacy218 import modify,export
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);path=next((ROOT/'samples/legacy').glob('*.hcamp'))
            v,_=migrate(path,root/'project')
            vault=Vault(root/'project');rev,_=modify(vault,v,'cn','76')
            with self.assertRaises(ValueError):export(vault,v,root/'old.hcamp')
            export(vault,rev,root/'new.hcamp')
            self.assertEqual(json.loads((root/'new.hcamp').read_text('utf8'))['params']['cn'],'76')


    def test_portable_dss(self):
        from application.legacy import migrate
        from application.legacy218 import portable
        from domain.project import digest
        import shutil
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            raw=json.loads(next((ROOT/'samples/legacy').glob('*.hcamp')).read_text('utf-8-sig'))
            raw.update(imports={},dss='local.dss')
            file=root/'old.hcamp';file.write_text(json.dumps(raw),encoding='utf8')
            shutil.copyfile(ROOT/'artifacts/218-6.dss',root/'local.dss')
            v,_=migrate(file,root/'vault')
            portable(Vault(root/'vault'),v,root/'package')
            self.assertEqual(digest(root/'local.dss'),digest(root/'package/series.dss'))
            self.assertEqual(json.loads((root/'package/project.hcamp').read_text('utf8'))['dss'],'series.dss')
