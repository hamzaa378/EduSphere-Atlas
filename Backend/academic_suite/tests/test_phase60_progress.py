import unittest
from academic_suite.phase60_progress import policy_preview
from core.exceptions import ValidationError


def row(e,c,t,g='4',credit='3',status='COMPLETED',code=None):
    return dict(enrollment_id=e,course_id=c,semester_id=t,grade_point=g,credits=credit,enrollment_status=status,course_code=code or f'C{c}',grade_code='G')

def preview(rows,**changes):
    return policy_preview({'records':rows},{**dict(repeat_policy='REVIEW',pass_point='3',target_credits='6',required_courses=['C1']),**changes})

class ProgressTests(unittest.TestCase):
    def test_weighted(self):
        p=preview([row(1,1,1,'4'),row(2,2,1,'2','6')]);self.assertEqual(p['weighted_mean'],'2.67');self.assertEqual(p['qualifying_credits'],'3');self.assertEqual(p['credit_gap'],'3');self.assertFalse(p['official'])
    def test_repeat(self):self.assertEqual(preview([row(1,1,1),row(2,1,2)])['status'],'REVIEW_REQUIRED')
    def test_highest(self):
        p=preview([row(1,1,1,'2'),row(2,1,2,'5')],repeat_policy='HIGHEST_GRADE');self.assertEqual(p['selected_attempts'][0]['enrollment_id'],2);self.assertEqual(p['qualifying_credits'],'3')
    def test_duplicate(self):self.assertIsNone(preview([row(1,1,1),row(2,1,1)],repeat_policy='HIGHEST_GRADE')['weighted_mean'])
    def test_mismatch(self):self.assertEqual(preview([row(1,1,1),row(2,1,2,credit='4')],repeat_policy='HIGHEST_GRADE')['blocked_courses'][0]['reason'],'CREDIT_MISMATCH')
    def test_enrolled(self):
        p=preview([row(1,1,1,status='ENROLLED')]);self.assertEqual(p['excluded_noncompleted_records'],1);self.assertEqual(p['qualifying_credits'],'0');self.assertIsNone(p['weighted_mean'])
    def test_checklist(self):self.assertFalse(preview([row(1,1,1)],target_credits=3,required_courses=['C2'])['scenario_targets_met'])
    def test_met(self):self.assertTrue(preview([row(1,1,1)],target_credits=3)['scenario_targets_met'])
    def test_ambiguous(self):self.assertEqual(preview([row(1,1,1,code='X'),row(2,2,1,code='X')],required_courses=['X'])['status'],'REVIEW_REQUIRED')
    def test_invalid(self):
        for kwargs in ({'pass_point':0},{'target_credits':True},{'repeat_policy':'OFFICIAL'},{'required_courses':['C1','c1']},{'extra':1}):
            with self.subTest(kwargs=kwargs),self.assertRaises(ValidationError):preview([],**kwargs)
    def test_empty(self):self.assertIsNone(preview([])['weighted_mean'])
