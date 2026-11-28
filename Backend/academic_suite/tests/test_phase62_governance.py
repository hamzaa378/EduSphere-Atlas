import unittest
from types import SimpleNamespace
from pathlib import Path
from academic_suite.phase62_governance import governance
from core.exceptions import BusinessRuleError, PermissionDeniedError
admin=SimpleNamespace(is_authenticated=True,role='ADMIN')
inst=SimpleNamespace(is_authenticated=True,role='INSTRUCTOR',instructor_id=2)
def row(kind='QUIZ',**kw):
    return dict({'component_id':1,'offering_id':4,'component_type':kind,'component_name':'Assessment','weight_percentage':100,'max_marks':20,'assignment_count':0,'quiz_count':int(kind=='QUIZ'),'exam_count':int(kind=='EXAM'),'question_count':5,'quiz_open_at':'2026-11-01','quiz_close_at':'2026-11-02','exam_date':'2026-11-02','exam_start':'10:00','exam_end':'11:00','assignment_due':None},**kw)
def check(rows):return governance(admin,4,lambda *a:False,lambda oid:rows)
class GovernanceTests(unittest.TestCase):
    def test_clean(self):self.assertEqual(check([row()])['flagged_components'],0)
    def test_no_components(self):self.assertEqual(check([])['findings'],['NO_COMPONENTS'])
    def test_missing(self):self.assertIn('MISSING_ACTIVITY',check([row(quiz_count=0)])['components'][0]['findings'])
    def test_wrong(self):self.assertIn('WRONG_ACTIVITY_TYPE',check([row(exam_count=1)])['components'][0]['findings'])
    def test_multiple(self):self.assertIn('MULTIPLE_ACTIVITIES',check([row(quiz_count=2)])['components'][0]['findings'])
    def test_quiz(self):self.assertEqual(check([row(question_count=0,quiz_open_at=None)])['components'][0]['findings'],['EMPTY_QUIZ','QUIZ_WINDOW_INCOMPLETE'])
    def test_window(self):self.assertIn('QUIZ_WINDOW_INVALID',check([row(quiz_open_at='2026-11-03')])['components'][0]['findings'])
    def test_exam(self):self.assertIn('EXAM_SLOT_INCOMPLETE',check([row('EXAM',exam_end='09:00')])['components'][0]['findings'])
    def test_assignment(self):self.assertIn('ASSIGNMENT_DEADLINE_MISSING',check([row('ASSIGNMENT',assignment_count=1)])['components'][0]['findings'])
    def test_other(self):self.assertEqual(check([row('OTHER')])['flagged_components'],0)
    def test_weight(self):self.assertIn('WEIGHT_NOT_100',check([row(weight_percentage=0)])['findings'])
    def test_duplicate(self):
        with self.assertRaises(BusinessRuleError):check([row(),row()])
    def test_invalid(self):
        for fields in ({'offering_id':5},{'max_marks':'NaN'},{'quiz_count':-1},{'weight_percentage':101}):
            with self.assertRaises(BusinessRuleError):check([row(**fields)])
    def test_bound(self):
        with self.assertRaises(BusinessRuleError):check([row()]*201)
    def test_role(self):
        for user in (inst,SimpleNamespace(role='STUDENT',is_authenticated=True)):
            with self.assertRaises(PermissionDeniedError):governance(user,4,lambda *a:False,lambda x:self.fail('Queried unauthorized inventory'))
        self.assertEqual(governance(inst,4,lambda i,o:(i,o)==(2,4),lambda o:[row()])['offering_id'],4)
    def test_projection(self):self.assertNotIn('secret',str(check([row(secret='answer',student_id=99)])))
    def test_wiring(self):
        root=Path(__file__).resolve().parents[1];sql=(root/'phase62_repository.py').read_text();self.assertIn('WHERE gs.OFFERING_ID=?',sql);self.assertNotIn('STUDENT_MARK',sql);self.assertIn('assessment-governance/',(root/'urls.py').read_text())
