import unittest
from application.boundaries import *
from application.river221 import *
from application.gis220 import Terrain,model,BAXTER
from app.river221 import QApplication,Qt
from studio import Studio
from PySide6.QtWidgets import QToolButton
from unittest.mock import patch

class SteadyStart(unittest.TestCase):
    def test_inputs(self):
        e=[{'up':0,'edge':0}]
        np.testing.assert_allclose(forcing(e,set(),2,5,0,0,{'0':[[0,1],[10,3]]})[:,0],[1,2,3])
        for bad in [{},{'0':[[0,1],[1,2],[10,1]]},{'0':[[0,1],[10,-1]]}]:
            with self.assertRaises(ValueError):forcing(e,set(),2,5,0,0,bad)
        x=np.arange(7.)
        self.assertEqual(zones(x,np.array([4,3,1,0,1,3,4]),.03,.05,2),[(0.,.05),(1.5,.03),(4.5,.05)])
        with self.assertRaises(ValueError):zones(x,x*0,.03,.05,2)
    def test_baxter(self):
        dem=Terrain(sorted(BAXTER.glob('*.tif')),.3048)
        lines=model(ROOT/'artifacts/Baxter220-4b6fb4/base.hdf')
        for spacing in [250,200]:
            with staging(ROOT/'artifacts') as d:
                ver,_=dem.publish(d,None,lines,{},dem.extract(lines,spacing=spacing))
                for dt,rise in [(.5,.2),(1.,.2),(5.,0.)]:
                    path,r=run(d,ver,dt=dt,rise=rise)
                    self.assertFalse(r['reverse_flow']);self.assertEqual(r['extended'],0)
                    self.assertLess(r['balance_max_m3'],1e-6)
                    with h5py.File(path/'result.h5') as f:
                        q=f['flow_m3s'][:];b=f['branch'][:]
                        np.testing.assert_allclose(q[:,b==0][:,-1]+q[:,b==1][:,-1],q[:,b==2][:,0],atol=1e-7,rtol=0)
                        if not rise:self.assertLess(float(abs(q-np.where(b==2,20.,10.)).max()),1e-7)
    def test_compact(self):
        app=QApplication.instance() or QApplication([])
        with staging(ROOT/'artifacts') as d,patch('studio.ROOT',d):
            w=Studio();w.setAttribute(Qt.WA_DontShowOnScreen);w.show()
            for width in [1366,1093,911,1920]:
                w.resize(width,650);app.processEvents()
                self.assertLessEqual(w.width(),width)
                pane=w.ribbonPages.currentWidget()
                for b in pane.findChildren(QToolButton):
                    if b.isVisible():self.assertLessEqual(b.mapTo(w,b.rect().topRight()).x(),width)
            w.close()
