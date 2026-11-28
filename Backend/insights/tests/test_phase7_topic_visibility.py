"""Phase 7 topic mastery visibility and non-leakage regression (no Oracle required)."""
import unittest
from test_phase3_insights import sandbox, principal, PermissionDeniedError


class TopicMasteryVisibilityTests(unittest.TestCase):
    def test_unenrolled_student_and_unassigned_instructor_are_rejected_first(self):
        for role in ('STUDENT','INSTRUCTOR'):
            env=sandbox()
            env['fetch_one'].side_effect=[{'offering_id':3},None]
            with self.subTest(role=role),self.assertRaises(PermissionDeniedError):
                env['offering_topic_mastery'](principal(role),3)
            env['fetch_all'].assert_not_called()

    def test_student_only_sees_released_closed_private_practice(self):
        env=sandbox()
        env['fetch_one'].side_effect=[{'offering_id':3},{'ok':1}]
        env['fetch_all'].side_effect=[
            [{'topic':'Recursion','kind':'PRACTICE','scored_responses':3,'student_count':1,'mean_percent':52.0}],
            [{'topic':'Recursion','quiz_id':165,'quiz_title':'Practice quiz'}],
        ]
        out=env['offering_topic_mastery'](principal('STUDENT'),3)
        self.assertEqual(out['scope'],'PRIVATE_RELEASED_PRACTICE')
        self.assertIsNone(out['topics'][0]['students'])
        self.assertEqual(out['recommended_quizzes'][0]['quiz_id'],165)
        queries=env['fetch_all'].call_args_list
        sql1,p1=queries[0].args
        self.assertIn('qa.STUDENT_ID=?',sql1)
        self.assertIn('q.COMPONENT_ID IS NULL',sql1)
        self.assertIn("q.ALLOW_MARK_VIEW='Y'",sql1)
        self.assertIn("g.GRADING_STATUS='RELEASED'",sql1)
        self.assertIn('q.CLOSE_AT<=LOCALTIMESTAMP',sql1)
        self.assertEqual(p1,(3,7))
        sql2,p2=queries[1].args
        self.assertIn('q.OFFERING_ID=?',sql2)
        self.assertEqual(p2,(3,'Recursion',7))
        self.assertNotIn('answer_key',str(out))
        self.assertNotIn('expected_output',str(out))
        self.assertFalse(any('UPDATE ' in c.args[0] for c in queries))

    def test_instructor_report_has_no_student_identifiers_or_answers(self):
        env=sandbox()
        env['fetch_one'].side_effect=[{'offering_id':3},{'ok':1}]
        env['fetch_all'].return_value=[{'topic':'Data structures','kind':'GRADED','scored_responses':8,
                                       'student_count':4,'mean_percent':82.25}]
        out=env['offering_topic_mastery'](principal('INSTRUCTOR'),3)
        self.assertEqual(out['scope'],'INSTRUCTOR_AGGREGATE')
        self.assertEqual(out['topics'][0]['students'],4)
        self.assertEqual(out['recommended_quizzes'],[])
        self.assertEqual(len(env['fetch_all'].call_args_list),1)
        self.assertNotIn('STUDENT_USERNAME',str(out))
        self.assertNotIn('CORRECT_OPTION',str(out))

if __name__=='__main__':unittest.main()
