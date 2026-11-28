import unittest,sys
from pathlib import Path
from administration.phase73_schema import BASE,NEW,PROJECTIONS,assess
ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'scripts'))
FLAGS=dict(registration=True,academic=True,holds=True,persistence=True,institutional=True,grade_governance=True)
class Schema(unittest.TestCase):
    def test_inventory(self):self.assertEqual(len(BASE),67);self.assertEqual(len(BASE|NEW),73);self.assertEqual(NEW,set(PROJECTIONS))
    def test_stage33(self):
        r=assess(33,BASE|NEW,0,FLAGS,lambda *a:None);self.assertEqual(r['status'],'PASS');self.assertEqual(len(r['projections']),25)
    def test_missing(self):self.assertEqual(assess(33,BASE,0,FLAGS,lambda *a:None)['status'],'REVIEW')
    def test_stage32(self):self.assertEqual(assess(32,BASE,0,{**FLAGS,'grade_governance':False},lambda *a:None)['status'],'PASS')
if __name__=='__main__':unittest.main()
