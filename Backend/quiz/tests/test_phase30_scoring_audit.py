"""Offline contract tests for the read-only assessment readiness scoring audit."""
import unittest
from quiz.assessment_readiness import evaluate

def question(qid,marks,order):
 return [dict(question_id=qid,question_type='MCQ_SINGLE',question_marks=marks,question_order=order,option_id=i,is_correct='Y' if i==1 else 'N') for i in (1,2)]
class AssessmentScoringAudit(unittest.TestCase):
 def test_valid_decimal_marks(self):
  report=evaluate(question(1,'2.00',1)+question(2,'1.50',2),official=False,attempts_started=False)
  self.assertEqual(report['total_marks'],'3.50');self.assertFalse(report['issues'])
 def test_duplicate_order(self):
  report=evaluate(question(1,1,1)+question(2,1,1),official=False,attempts_started=False)
  self.assertTrue(any('Duplicate question order' in x for x in report['issues']))
 def test_reject_nonfinite_or_out_of_bounds_marks(self):
  for score in ('NaN','Infinity','-1','0','1.234','1001'):
   with self.subTest(score=score):
    report=evaluate(question(1,score,1),official=False,attempts_started=False)
    self.assertIsNone(report['total_marks'])
 def test_empty_quiz_not_valid_mcq_pool(self):
  report=evaluate([],official=True,attempts_started=False)
  self.assertFalse(report['all_single_answer_mcq']);self.assertTrue(report['issues'])
 def test_no_secret_fields(self):
  report=evaluate(question(1,2,1),official=True,attempts_started=False)
  self.assertNotIn('is_correct',report);self.assertNotIn('options',report);self.assertFalse(report['official_subset_selection_enabled'])
if __name__=='__main__':unittest.main()
