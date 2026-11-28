"""Read-only access and payload contract for Phase 6 trends."""
import unittest
from types import SimpleNamespace
from test_phase3_insights import sandbox, principal, PermissionDeniedError

class Phase6TrendsTests(unittest.TestCase):
    def test_student_is_denied_before_database_queries(self):
        env=sandbox()
        with self.assertRaises(PermissionDeniedError):
            env['offering_learning_trends'](principal('STUDENT'),3)
        env['fetch_one'].assert_not_called(); env['fetch_all'].assert_not_called()

    def test_unassigned_instructor_cannot_read_trends(self):
        env=sandbox();env['fetch_one'].side_effect=[{'offering_id':3},None]
        with self.assertRaises(PermissionDeniedError):
            env['offering_learning_trends'](principal('INSTRUCTOR'),3)
        env['fetch_all'].assert_not_called()

    def test_practice_and_graded_remain_separate_and_scoped(self):
        env=sandbox(); env['fetch_one'].side_effect=[{'offering_id':3},{'ok':1}]
        env['fetch_all'].side_effect=[
            [{'week_key':'2026-45','quiz_kind':'PRACTICE','submitted_attempts':2,'scored_attempts':1,'mean_percent':80},
             {'week_key':'2026-45','quiz_kind':'GRADED','submitted_attempts':1,'scored_attempts':0,'mean_percent':None}],
            [{'question_type':'CODING','graded_responses':5,'mean_percent':60}],
        ]
        result=env['offering_learning_trends'](principal('INSTRUCTOR'),3)
        self.assertEqual([x['kind'] for x in result['weekly_attempts']],['PRACTICE','GRADED'])
        self.assertIsNone(result['weekly_attempts'][1]['mean_percent'])
        self.assertEqual(result['question_types'][0]['mean_percent'],60)
        self.assertEqual(result['window_days'],84)
        self.assertFalse(result['official_marks_updated'])
        for call in env['fetch_all'].call_args_list:
            sql,params=call.args
            self.assertEqual(params,(3,))
            self.assertIn('OFFERING_ID',sql)
            self.assertNotIn('UPDATE ',sql)
        self.assertNotIn('expected_output',str(result))
        self.assertNotIn('answer_key',str(result))

if __name__=='__main__': unittest.main()
