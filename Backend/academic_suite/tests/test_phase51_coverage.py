import unittest
from academic_suite.phase51_coverage import coverage
C=[{'component_id':1,'component_name':'Quiz','component_type':'QUIZ'}, {'component_id':2,'component_name':'Lab','component_type':'ASSIGNMENT'}]
def student(a,b):
    return {'components':[{'component_id':1,'has_mark':a},{'component_id':2,'has_mark':b}]}
class CoverageTests(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(coverage([],[])['missing_cells'],0)
    def test_no_components(self):
        self.assertEqual(coverage([], [{'components':[]}])['enrollments_without_marks'],0)
    def test_no_roster(self):
        self.assertEqual(coverage(C,[])['components'][0]['recorded'],0)
    def test_mixed(self):
        r=coverage(C,[student(True,False),student(True,True),student(False,False)])
        self.assertEqual((r['recorded_cells'],r['missing_cells'],r['enrollments_with_missing'],r['enrollments_without_marks']),(3,3,2,1))
        self.assertEqual(r['components'][0]['recorded'],2)
    def test_zero_recorded(self):
        s=student(True,True);s['components'][0]['marks_obtained']='0';self.assertEqual(coverage(C,[s])['recorded_cells'],2)
    def test_duplicate(self):
        with self.assertRaises(ValueError): coverage(C+C,[])
    def test_missing_projection(self):
        with self.assertRaises(ValueError): coverage(C,[{'components':[]}])
    def test_unknown(self):
        s=student(True,False);s['components'][0]['component_id']=3
        with self.assertRaises(ValueError): coverage(C,[s])
    def test_nonboolean(self):
        with self.assertRaises(ValueError): coverage(C,[student(1,False)])
    def test_no_private_projection(self):
        s=student(True,True);s['student_id']=42;s['components'][0]['mark_id']=50
        r=coverage(C,[s]);self.assertNotIn('student_id',str(r));self.assertNotIn('mark_id',str(r))
