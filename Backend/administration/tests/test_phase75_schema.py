import unittest,sys
from pathlib import Path
from administration.phase75_schema import BASE,NEW,PROJECTIONS,COLUMNS,assess
ROOT=Path(__file__).resolve().parents[3];sys.path.insert(0,str(ROOT/'scripts'))
FLAGS=dict(registration=True,academic=True,holds=True,persistence=True,institutional=True,grade_governance=True,final_workflows=True)
class Schema(unittest.TestCase):
    def test_inventory(self):self.assertEqual(len(BASE),73);self.assertEqual(len(BASE|NEW),76)
    def test_stage34(self):self.assertEqual(assess(34,BASE|NEW,0,FLAGS,lambda *a:None)['status'],'PASS')
    def test_partial(self):self.assertEqual(assess(34,BASE,0,FLAGS,lambda *a:None)['status'],'REVIEW')
    def test_old(self):self.assertEqual(assess(33,BASE,0,{**FLAGS,'final_workflows':False},lambda *a:None)['status'],'PASS')
    def test_no_activation(self):self.assertEqual(assess(34,BASE|NEW,0,{**FLAGS,'final_workflows':False},lambda *a:None)['status'],'REVIEW')
    def test_columns(self):
        def probe(t,c):
            if 'GRANT_STATE' in c:raise RuntimeError()
        self.assertEqual(assess(34,BASE|NEW,0,FLAGS,probe)['status'],'REVIEW')
if __name__=='__main__':unittest.main()
