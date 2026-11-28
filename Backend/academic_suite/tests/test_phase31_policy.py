"""No-Oracle data-protection and grade arithmetic regression tests."""
import pathlib, sys, unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[2]))
from academic_suite.policy import (identifier,score,text,assessment_draft,weighted_total,
    safe_receipt_state,canonical_draft)


def valid_draft():
    return {'title':'Midterm blueprint','mode':'OFFICIAL','instructions':'Read all instructions.',
        'sections':[{'name':'Multiple choice','question_ids':[11,12,13],
                    'draw_count':2,'marks_each':'2.50'}]}


class AcademicPolicyTests(unittest.TestCase):
    def test_identifier_rejects_boolean(self):
        for x in (True,False,'1.0','01',0,-1,[],2**45,None):
            with self.subTest(x=x),self.assertRaises(ValueError): identifier(x)
    def test_identifier_accepts_int(self):self.assertEqual(identifier('21'),21)
    def test_score_validation(self):
        for x in (True,'NaN','Infinity','-1','5.001','hello',None,{}):
            with self.subTest(x=x),self.assertRaises(ValueError):score(x)
    def test_score_caps_maximum(self):
        with self.assertRaises(ValueError):score('8.50','8.49')
    def test_score_preserves_decimal(self):self.assertEqual(str(score('3.30')),'3.30')
    def test_text_limits(self):
        for x in ('hi',None,3,' '*30):
            with self.subTest(x=x),self.assertRaises(ValueError):text(x,'reason',10,30)
    def test_assessment_draft_valid(self):
        out=assessment_draft(valid_draft())
        self.assertEqual(out['selected_count'],2)
        self.assertEqual(out['planned_total_marks'],'5.00')
        self.assertFalse(out['official_randomization_executable'])
        self.assertNotIn('correct_answer',canonical_draft(out))
    def test_draft_duplicate_ids(self):
        d=valid_draft();d['sections'][0]['question_ids']=[11,11,12]
        with self.assertRaises(ValueError):assessment_draft(d)
    def test_draft_rejects_question_reuse_between_sections(self):
        d=valid_draft()
        d['sections'].append({'name':'Second section','question_ids':[13,14],
                            'draw_count':1,'marks_each':'1.00'})
        with self.assertRaisesRegex(ValueError,'more than one section'):
            assessment_draft(d)
    def test_draft_too_many_drawn(self):
        d=valid_draft();d['sections'][0]['draw_count']=4
        with self.assertRaises(ValueError):assessment_draft(d)
    def test_draft_rejects_unrecognized_answer_fields(self):
        d=valid_draft();d['correct_answers']=[1,2]
        with self.assertRaises(ValueError):assessment_draft(d)
    def test_draft_rejects_hidden_tests(self):
        d=valid_draft();d['sections'][0]['hidden_tests']=['supersecret']
        with self.assertRaises(ValueError):assessment_draft(d)
    def test_draft_rejects_oversize(self):
        d=valid_draft();d['instructions']='a'*3001
        with self.assertRaises(ValueError):assessment_draft(d)
    def test_weights_exclude_vs_zero(self):
        rows=[dict(component_id=1,weight_percentage=20,max_marks=10),
              dict(component_id=2,weight_percentage=80,max_marks=20)]
        out=weighted_total(rows,{1:'5'},'exclude')
        self.assertEqual(out['percentage'],'50.00')
        self.assertEqual(weighted_total(rows,{1:5},'zero')['percentage'],'10.00')
    def test_weighted_total_sums(self):
        rows=[dict(component_id=1,weight_percentage='40',max_marks=20),
              dict(component_id=2,weight_percentage='60',max_marks=40)]
        out=weighted_total(rows,{1:16,2:32},'exclude')
        self.assertEqual(out['percentage'],'80.00')
        self.assertTrue(out['complete'])
    def test_weighted_marks_missing_not_zero_by_default(self):
        rows=[dict(component_id=1,weight_percentage=100,max_marks=20)]
        self.assertIsNone(weighted_total(rows,{},'exclude')['percentage'])
    def test_weights_over_100_rejected(self):
        rows=[dict(component_id=1,weight_percentage=60,max_marks=10),
              dict(component_id=2,weight_percentage=60,max_marks=10)]
        with self.assertRaises(ValueError):weighted_total(rows,{},'zero')
    def test_score_above_max_rejected(self):
        with self.assertRaises(ValueError):weighted_total(
            [dict(component_id=1,weight_percentage=100,max_marks=10)],{1:11})
    def test_recovery_state(self):
        self.assertEqual(safe_receipt_state(None,'READY'),'IN_PROGRESS')
        self.assertEqual(safe_receipt_state(None,'QUIZ_CLOSED'),'FINALIZATION_REQUIRED')
        self.assertEqual(safe_receipt_state(None,'DURATION_EXPIRED'),'FINALIZATION_REQUIRED')
        self.assertEqual(safe_receipt_state('2026-11-22','READY'),'SUBMITTED')
        self.assertEqual(safe_receipt_state(None,'OTHER'),'UNAVAILABLE')
    def test_duplicate_component_rejected(self):
        with self.assertRaises(ValueError):weighted_total([
            dict(component_id=1,weight_percentage=20,max_marks=10),
            dict(component_id=1,weight_percentage=80,max_marks=10)],{})

if __name__=='__main__':unittest.main()
