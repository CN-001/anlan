import unittest,os,json
from application.gis220 import *
from application.bundle220 import capture,restore
from adapters.dss218 import package,reopen
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from app.gis220 import SurveyGIS

class Integration(unittest.TestCase):
    def test_cycle(self):
        with self.assertRaises(ValueError):network([[[0,0],[500,0]],[[500,0],[0,0]]],1,50,20,1)
    def test_baxter(self):
        app=QApplication.instance() or QApplication([])
        dem=Terrain(sorted(BAXTER.glob('*.tif')),.3048)
        with staging(ROOT/'artifacts') as tmp:
            args=(tmp,dem,model(ROOT/'artifacts/Baxter220-4b6fb4/base.hdf'))
            w=SurveyGIS(None,args)
            self.assertEqual(len(w.data[1]),124)
            w.fields['spacing'].setValue(300);w.extract();w.save()
            self.assertTrue(w.v,w.info.text())
            v,m=w.vault.current()
            self.assertEqual(len(import_lines(w.vault.path(m['files']['model.gpkg']),'reaches',dem.crs)),3)
            w=SurveyGIS(None,args)
            self.assertEqual(w.config['spacing'],300)
            self.assertLess(len(w.data[1]),124)
            w.fields['spacing'].setValue(250);w.extract()
            w.setAttribute(Qt.WA_DontShowOnScreen);w.show();app.processEvents();w.grab().save(str(ROOT/'design/220-gis.png'))
    def test_exchange(self):
        for entry in [BAXTER.parent/'Baxter.prj',ROOT/'artifacts/native219-HMS-c4db3223d7/source/castro.hms']:
            with staging(ROOT/'artifacts') as tmp:
                _,m=capture(entry,tmp/'store')
                out=restore(tmp/'store',tmp/'dest')
                self.assertEqual(digest(entry),digest(out))
                print(entry.name,len(m['files']))
                with self.assertRaises(ValueError):restore(tmp/'store',tmp/'dest')
    def test_metadata(self):
        for v in (6,7):
            with self.subTest(v=v),staging(ROOT/'artifacts') as tmp:
                d=tmp/'pkg'
                meta=dict(notes=['断面','测站'],quality=[0,1],time_zone='UTC')
                package(d,v,'/TEST/B/FLOW//1Hour/OBS/','2026-01-01T01:00',60,'CFS','INST-VAL',[2.,3.],meta)
                self.assertEqual(reopen(d)[1],meta)
                p=d/'metadata.json'
                p.write_text(p.read_text('utf8').replace('断面','改动'),'utf8')
                with self.assertRaises(ValueError):reopen(d)

