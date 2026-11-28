import unittest
from administration.phase67_schema import NEW,visible_schema,assess
from administration.phase48_inventory import expected_tables
class Phase67Schema(unittest.TestCase):
    def test_old(self):self.assertEqual(visible_schema(expected_tables(30),{})['visible_stage'],'30')
    def test_new(self):self.assertEqual(visible_schema(expected_tables(30)|NEW,{'persistence':True})['visible_stage'],'31')
    def test_partial(self):self.assertEqual(visible_schema(expected_tables(30)|{'EDU67_EVIDENCE'}, {})['status'],'REVIEW')
    def test_enabled_missing(self):self.assertEqual(visible_schema(expected_tables(30),{'persistence':True})['status'],'REVIEW')
    def test_new_projection(self):
        seen=[];r=assess(31,expected_tables(30)|NEW,0,{},lambda t,c:seen.append(t));self.assertEqual(r['status'],'PASS');self.assertEqual(len(seen),16)
    def test_wrong_stage(self):self.assertEqual(assess(30,expected_tables(30)|NEW,0,{},lambda *a:None)['status'],'REVIEW')
    def test_wrong_stage_flags(self):self.assertEqual(assess(30,expected_tables(30),0,{'persistence':True},lambda *a:None)['status'],'REVIEW')
    def test_missing_projection(self):
        def probe(t,c):
            if t=='EDU67_BOOKMARK':raise RuntimeError()
        self.assertEqual(assess(31,expected_tables(30)|NEW,0,{},probe)['status'],'REVIEW')
