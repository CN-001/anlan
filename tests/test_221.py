import unittest
from application.river221 import *
from application.gis220 import Terrain,BAXTER,model,network
from application.junction221 import split_tributaries
from app.gis220 import SurveyGIS
from app.river221 import River,QApplication,Qt
from PySide6.QtCore import QEventLoop,QTimer

class RiverTest(unittest.TestCase):
    def test_split(self):
        lines=split_tributaries([[[0,0],[100,0]],[[50,30],[50,.2]]],1)
        edges,_=network(lines,1,10,4,1)
        self.assertEqual(len(edges),3)
        self.assertEqual(edges[0][2],edges[1][2])
        self.assertEqual(edges[0][2],edges[2][1])
        self.assertEqual(len(split_tributaries([[[0,0],[100,0]],[[50,30],[50,-30]]],1)),2)
    def test_lake(self):
        dem=Terrain(sorted(BAXTER.glob('*.tif')),.3048)
        with staging(ROOT/'artifacts') as d:
            lines=[np.array([[0.,0.],[500./dem.unit,0.]])]
            edges,cuts=network(lines,dem.unit,100,30,1)
            x=np.arange(0,31,5)
            z=np.array([[4,2,0,0,0,2,4]]*len(cuts),float)
            v,_=dem.publish(d,None,lines,{},(edges,cuts,x,z))
            path,r=run(d,v,inflow=0.,depth=1.,rise=0.,dt=5.)
            self.assertLess(max(map(abs,r['flow_range_m3s'])),1e-9)
            self.assertLess(max(abs(a-1) for a in r['stage_range_m']),1e-10)
            path,r=run(d,v,inflow=1.,depth=1.,rise=0.,dt=5.)
            self.assertLess(max(abs(a-1) for a in r['flow_range_m3s']),1e-5)
            z[0,0]=np.nan
            v2,_=dem.publish(d,v,lines,{},(edges,cuts,x,z))
            with self.assertRaises(ValueError):run(d,v)
            with self.assertRaises(ValueError):run(d,v2)
    def test_workflow(self):
        app=QApplication.instance() or QApplication([])
        dem=Terrain(sorted(BAXTER.glob('*.tif')),.3048)
        with staging(ROOT/'artifacts') as d:
            args=(d,dem,model(ROOT/'artifacts/Baxter220-4b6fb4/base.hdf'))
            w=SurveyGIS(None,args);w.save()
            result=[]
            for spacing in (250,200):
                if spacing!=250:
                    w.fields['spacing'].setValue(spacing);w.extract();w.save()
                box=River(w);box.inputs["dt"].setValue(.5);box.setAttribute(Qt.WA_DontShowOnScreen);box.show()
                loop=QEventLoop();box.worker.finished.connect(loop.quit)
                box.start();QTimer.singleShot(130000,loop.quit);loop.exec();app.processEvents()
                self.assertFalse(box.worker.isRunning())
                self.assertGreater(box.sel.count(),0,box.status.text())
                self.assertEqual(box.table.rowCount(),12)
                self.assertEqual(box.sel.count(),len(w.data[1]))
                self.assertFalse(box.grab().isNull())
                result.append(float(box.data['flow_m3s'][-1,-1]))
                box.close()
            self.assertNotAlmostEqual(*result,places=7)
