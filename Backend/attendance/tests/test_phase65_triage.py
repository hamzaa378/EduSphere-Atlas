import unittest
from types import SimpleNamespace
from attendance.phase65_triage import triage
from core.exceptions import BusinessRuleError,PermissionDeniedError,ValidationError
ADMIN=SimpleNamespace(role='ADMIN',is_authenticated=True)
def row(e=1,s=1,o=1,**kw):return dict(enrollment_id=e,student_id=s,offering_id=o,semester_id=4,course_code='CS101',section_code='A',expected=4,recorded=4,present=2,late=0,absent=2,excused=0,**{})|kw
class Triage(unittest.TestCase):
 def report(self,rows,threshold=75):return triage(ADMIN,4,threshold,lambda t:rows)
 def test_empty(self):self.assertEqual(self.report([])['offerings'],[])
 def test_below(self):self.assertEqual(self.report([row()])['offerings'][0]['below_target'],1)
 def test_missing_not_absent(self):
  r=self.report([row(recorded=0,present=0,absent=0)])['offerings'][0];self.assertEqual((r['missing'],r['below_target'],r['no_records']),(4,0,1))
 def test_no_sessions(self):
  r=self.report([row(expected=0,recorded=0,present=0,absent=0)])['offerings'][0];self.assertEqual((r['no_expected_sessions'],r['no_records']),(1,0))
 def test_zero_rate(self):self.assertEqual(self.report([row(present=0,absent=4)])['offerings'][0]['below_target'],1)
 def test_exact_boundary(self):self.assertEqual(self.report([row(present=3,absent=1)])['offerings'][0]['below_target'],0)
 def test_scope(self):
  with self.assertRaises(BusinessRuleError):self.report([row(semester_id=3)])
 def test_duplicate(self):
  with self.assertRaises(BusinessRuleError):self.report([row(),row(e=2)])
 def test_invalid_count(self):
  with self.assertRaises(BusinessRuleError):self.report([row(recorded=3)])
 def test_no_student_ids(self):self.assertNotIn('student_id',str(self.report([row()])))
 def test_invalid_target(self):
  with self.assertRaises(ValidationError):self.report([],0)
 def test_denied_before_queries(self):
  with self.assertRaises(PermissionDeniedError):triage(SimpleNamespace(role='STUDENT'),4,75,None)
