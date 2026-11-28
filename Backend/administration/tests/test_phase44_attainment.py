import unittest
from types import SimpleNamespace
from academic_suite.attainment import attainment
from core.exceptions import ValidationError, BusinessRuleError, PermissionDeniedError

ADMIN=SimpleNamespace(role='ADMIN',is_authenticated=True)
STAFF=SimpleNamespace(role='INSTRUCTOR',is_authenticated=True,instructor_id=7)
STUDENT=SimpleNamespace(role='STUDENT',is_authenticated=True)
P={'threshold_percent':60,'outcomes':[{'code':'CLO1','component_ids':[1,2]}]}
ROWS=[{'component_id':1,'expected_count':10,'valid_count':8,'achieved_count':6}, {'component_id':2,'expected_count':10,'valid_count':7,'achieved_count':3}]
def run(p=P,rows=ROWS,user=ADMIN,owns=lambda i,o:True):
    return attainment(user,5,p,owns,lambda o,t:rows)
class AttainmentTests(unittest.TestCase):
    def test_rates(self):
        v=run();r=v['outcomes'][0];self.assertEqual(r['attainment_percent'],'60.00');self.assertEqual(r['coverage_percent'],'75.00');self.assertFalse(v['mapping_saved'])
    def test_small(self):
        r=run(rows=[ROWS[0],{'component_id':2,'expected_count':4,'valid_count':4,'achieved_count':4}])['outcomes'][0];self.assertTrue(r['suppressed']);self.assertIsNone(r['attained_observations'])
    def test_student(self):
        with self.assertRaises(PermissionDeniedError):run(user=STUDENT)
    def test_foreign(self):
        with self.assertRaises(PermissionDeniedError):run(user=STAFF,owns=lambda i,o:False)
    def test_owned(self):self.assertEqual(run(user=STAFF)['offering_id'],5)
    def test_foreign_component(self):
        with self.assertRaises(ValidationError):run(p={'threshold_percent':60,'outcomes':[{'code':'CLO','component_ids':[99]}]})
    def test_duplicate(self):
        with self.assertRaises(ValidationError):run(p={'threshold_percent':60,'outcomes':[{'code':'CLO','component_ids':[1,1]}]})
    def test_duplicate_code(self):
        with self.assertRaises(ValidationError):run(p={'threshold_percent':60,'outcomes':[{'code':'CLO','component_ids':[1]},{'code':'clo','component_ids':[2]}]})
    def test_bad_threshold(self):
        for v in (0,-1,101,True,'NaN'):
            with self.subTest(v=v), self.assertRaises(ValidationError):run(p={**P,'threshold_percent':v})
    def test_bad_aggregate(self):
        with self.assertRaises(BusinessRuleError):run(rows=[{**ROWS[0],'achieved_count':9},ROWS[1]])
    def test_bound(self):
        with self.assertRaises(BusinessRuleError):run(rows=ROWS*101)
