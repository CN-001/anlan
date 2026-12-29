import unittest,tempfile
from pathlib import Path
from unittest.mock import patch
from studio import Studio,QApplication,Qt
from app.section_editor import Editor,Move
from application.section218 import calculate,geometry
from PySide6.QtCore import QEventLoop,QTimer
import numpy as np

class Workspace218(unittest.TestCase):
    def test_recompute(self):
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as td,patch('studio.ROOT',Path(td)):
            w=Studio();w.setAttribute(Qt.WA_DontShowOnScreen);w.show()
            for width,height in [(1366,768),(1093,614),(1024,550)]:
                w.resize(width,height);app.processEvents()
                self.assertLessEqual(w.width(),width);self.assertLessEqual(w.height(),height)
            w.select(30)
            e=Editor(w);e.setAttribute(Qt.WA_DontShowOnScreen);e.show();app.processEvents()
            z=e.canvas.points[28,1]
            e.undo.push(Move(e.canvas,28,z+.2));e.undo.undo();self.assertAlmostEqual(e.canvas.points[28,1],z)
            e.undo.redo();e.boxes[1].setValue(.033)
            loop=QEventLoop();e.proc.finished.connect(loop.quit);QTimer.singleShot(10000,loop.quit)
            e.start();loop.exec();app.processEvents()
            self.assertEqual(e.table.rowCount(),102,e.msg.text())
            self.assertEqual(w.project.version,2)
            self.assertNotEqual(e.table.item(70,5).text(),e.table.item(70,6).text())
            e.close();w.close()
            w=Studio();w.select(30)
            self.assertAlmostEqual(geometry(w.project,w.data,30)[28,1],z+.2)
            self.assertEqual(w.boxes[1].value(),.033)
            e=Editor(w);self.assertEqual(e.table.rowCount(),102);self.assertIsNotNone(e.table.item(70,5))
            e.close();w.close()

