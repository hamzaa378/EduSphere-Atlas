import unittest,importlib.util
from pathlib import Path
from administration.phase69_schema import NEW,assess,visible_schema
from administration.phase67_schema import NEW as P31
from administration.phase48_inventory import expected_tables
ROOT=Path(__file__).resolve().parents[3]
class SchemaTests(unittest.TestCase):
    def test_stage32(self):
        seen=[];d=assess(32,expected_tables(30)|P31|NEW,0,{'institutional':True,'persistence':True},lambda t,c:seen.append(t));self.assertEqual(d['status'],'PASS');self.assertEqual(len(seen),19);self.assertEqual(d['visibility']['visible_stage'],'32')
    def test_partial(self):self.assertEqual(visible_schema(expected_tables(30)|P31|{'EDU68_EXTENSION'},{'institutional':True})['status'],'REVIEW')
    def test_wrong_stage(self):self.assertEqual(assess(31,expected_tables(30)|P31,0,{'institutional':True},lambda *a:None)['status'],'REVIEW')
    def test_missing_probe(self):
        def f(t,c):
            if t=='EDU69_REQUIRED':raise RuntimeError()
        self.assertEqual(assess(32,expected_tables(30)|P31|NEW,0,{},f)['status'],'REVIEW')
