"""Portable checks of existing rubric and CSV write boundaries."""
import json
import unittest
from unittest.mock import Mock
from core.exceptions import ValidationError
from assignments.rubrics import normalize_rubric, grade_rubric
import test_phase2_rubrics as legacy
workflow=legacy.workflow

class Preview4B(unittest.TestCase):
    def csv(self, content):
        env=legacy.WorkflowRules().base()
        env['AssignmentWorkflow']=type('Dummy',(),{'bulk_feedback':Mock(return_value={'updated':1})})
        return workflow('import_csv',env),env

    def test_bom_is_supported(self):
        fn,env=self.csv('')
        fn(1,2,'\ufeffsubmission_id,feedback,review_revision\n1,Good,'+legacy.revision(1)+'\n')
        self.assertEqual(env['AssignmentWorkflow'].bulk_feedback.call_args.args[2],[{'submission_id':'1','feedback':'Good','review_revision':legacy.revision(1)}])

    def test_short_csv_row_rejected_even_optional_column(self):
        fn,env=self.csv('')
        with self.assertRaises(ValidationError): fn(1,2,'submission_id,feedback,practice_marks\n1,Good\n')
        env['AssignmentWorkflow'].bulk_feedback.assert_not_called()

    def test_utf8_byte_limit(self):
        fn,env=self.csv('')
        with self.assertRaises(ValidationError): fn(1,2,'submission_id,feedback\n1,'+'é'*33000)
        env['AssignmentWorkflow'].bulk_feedback.assert_not_called()

    def test_invalid_unicode_rejected(self):
        fn,env=self.csv('')
        with self.assertRaises(ValidationError): fn(1,2,'submission_id,feedback\n1,\ud800')
        env['AssignmentWorkflow'].bulk_feedback.assert_not_called()

    def test_valid_blank_optional_csv_field_preserves_marks(self):
        fn,env=self.csv('')
        fn(1,2,'submission_id,feedback,practice_marks,review_revision\n1,Good,,'+legacy.revision(1)+'\n')
        self.assertEqual(env['AssignmentWorkflow'].bulk_feedback.call_args.args[2],[{'submission_id':'1','feedback':'Good','review_revision':legacy.revision(1)}])

    def test_feedback_only_does_not_set_points_on_rubric(self):
        env=legacy.WorkflowRules().base();fn=workflow('bulk_feedback',env)
        self.assertEqual(fn(28,9,[{'submission_id':5,'feedback':'New','review_revision':legacy.revision(5)}]),{'updated':1,'official_marks_updated':False,'review_revisions':{'5':legacy.revision(5)}})
        env['record_submission_feedback'].assert_called_once_with(28,5,'New',None,False)

    def test_serialized_rubric_storage_limit(self):
        # Exact database serialization includes whitespace; compact encoding was smaller.
        crit=[{'id':f'c{i}','name':'x'*80,'description':'y'*300,'max_points':1} for i in range(9)]
        for n in range(9): crit[n]['description']='y'*260
        raw={'criteria':crit}
        # Search the boundary where compact would pass but actual JSON would exceed.
        for size in range(220,301):
            for c in crit: c['description']='y'*size
            norm={'criteria':[dict(c,max_points=1.0) for c in crit],'max_points':9.0}
            if len(json.dumps(norm,separators=(',',':')))<=3900<len(json.dumps(norm)):
                with self.assertRaises(ValidationError):normalize_rubric(raw)
                break
        else:self.fail('Boundary fixture not found')

    def test_zero_is_valid_rubric_score(self):
        r=normalize_rubric({'criteria':[{'id':'a','name':'A','max_points':10}]})
        self.assertEqual(grade_rubric(r,{'a':0}),({'a':0.0},0.0))
