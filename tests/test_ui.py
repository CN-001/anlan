import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from studio import Studio,QApplication,Qt
from domain.spatial_index import closest

class Desktop(unittest.TestCase):
    def test_edit(self):
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as tmp, patch('studio.ROOT',Path(tmp)):
            w=Studio()
            w.setAttribute(Qt.WA_DontShowOnScreen);w.show();app.processEvents()
            x,y=w.data.lines[30][0]
            self.assertEqual(closest(w.map.geometry,w.map.index,x,y,.01),30)
            w.toggle(2);self.assertFalse(w.map.layers[2]);w.allLayers()
            w.boxes[1].setValue(.031);w.save();w.select(29);w.select(30)
            self.assertEqual(w.boxes[1].value(),.031)
            w.locate()
            for j in range(6):
                w.tabs.setCurrentIndex(j);app.processEvents()
                self.assertEqual(w.stack.currentIndex(),j)
            from app.archive import Archive
            from application.legacy import migrate
            from domain.project import ROOT
            base=Path(tmp)/'projects'
            for path in (ROOT/'samples/legacy').glob('*.hcamp'):migrate(path,base/path.stem)
            view=Archive(w,base)
            self.assertEqual(view.projects.count(),2)
            for i in range(2):
                view.projects.setCurrentIndex(i)
                self.assertEqual(len(view.scene.items()),2)
                import json
                source=ROOT/'samples/legacy'/(view.projects.currentText()+'.hcamp')
                expected=json.loads(source.read_text('utf-8-sig'))['params']
                actual={view.params.item(j,0).text():view.params.item(j,1).text() for j in range(view.params.rowCount())}
                self.assertEqual(actual,{k:str(v) for k,v in expected.items()})
            self.assertEqual(w.boxes[1].value(),.031)
            w.close()



