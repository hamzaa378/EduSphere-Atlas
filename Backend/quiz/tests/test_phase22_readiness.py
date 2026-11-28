"""Isolated audit rules, no Oracle required."""
import importlib.util,unittest
from pathlib import Path
spec=importlib.util.spec_from_file_location('audit',Path(__file__).resolve().parents[1]/'assessment_readiness.py')
audit=importlib.util.module_from_spec(spec);spec.loader.exec_module(audit)
class AuditTests(unittest.TestCase):
    def rows(self):
        return [{'question_id':1,'question_type':'MCQ_SINGLE','question_marks':2,'option_id':1,'is_correct':'Y'},
                {'question_id':1,'question_type':'MCQ_SINGLE','question_marks':2,'option_id':2,'is_correct':'N'},
                {'question_id':2,'question_type':'MCQ_SINGLE','question_marks':2,'option_id':3,'is_correct':'Y'},
                {'question_id':2,'question_type':'MCQ_SINGLE','question_marks':2,'option_id':4,'is_correct':'N'}]
    def test_valid_structure(self):
        r=audit.evaluate(self.rows(),official=True,attempts_started=False)
        self.assertEqual(r['question_count'],2);self.assertFalse(r['issues'])
        self.assertFalse(r['official_subset_selection_enabled'])
    def test_broken_key_is_detected(self):
        rows=self.rows();rows[1]['is_correct']='Y'
        self.assertTrue(audit.evaluate(rows,official=True,attempts_started=False)['issues'])
    def test_unequal_marks_are_reported(self):
        rows=self.rows();rows[-1]['question_marks']=3;rows[-2]['question_marks']=3
        self.assertFalse(audit.evaluate(rows,official=True,attempts_started=False)['equal_question_marks'])
    def test_attempts_started_freezes_authoring(self):
        r=audit.evaluate(self.rows(),official=True,attempts_started=True)
        self.assertIn('Attempts already started', ' '.join(r['issues']))
    def test_empty_quiz_is_not_ready(self):
        self.assertTrue(audit.evaluate([],official=False,attempts_started=False)['issues'])
if __name__=='__main__':unittest.main()
