import unittest,tempfile,sqlite3
from pathlib import Path
from application.session import open_project
from domain.project import digest
from contextlib import closing

class Workspace(unittest.TestCase):
    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as td:
            m,p=open_project(td)
            self.assertEqual(m.h.shape,(289,61))
            with closing(sqlite3.connect(m.geo)) as db:
                self.assertEqual(db.execute("select count(*) from rtree_cross_sections_geom").fetchone()[0],61)
            with self.assertRaises(ValueError):p.save(m.uid(0),[1,float("nan"),1])
            p.save(m.uid(30),[.07,.033,.07])
            new,q=open_project(td)
            self.assertEqual(q.load(new.uid(30),None),[.07,.033,.07])
            self.assertIsNone(q.load(new.uid(31),None))
            self.assertEqual(digest(m.source),p.key)
            next(Path(td).glob('*.h5')).write_bytes(b'broken')
            with self.assertRaises(OSError):open_project(td)

