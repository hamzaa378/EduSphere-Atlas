"""Phase 10: weekly topic trajectories are read-only, privacy-bounded and scoped."""
from datetime import datetime
from unittest import TestCase
from test_phase3_insights import sandbox, principal, PermissionDeniedError


class TopicTrajectoryTests(TestCase):
    def test_course_authorization_runs_before_query(self):
        for role in ('STUDENT','INSTRUCTOR'):
            env=sandbox()
            env['fetch_one'].side_effect=[{'offering_id':3},None]
            with self.subTest(role=role),self.assertRaises(PermissionDeniedError):
                env['offering_topic_trajectory'](principal(role),3)
            env['fetch_all'].assert_not_called()

    def test_student_gets_only_released_closed_own_practice_and_no_identity(self):
        env=sandbox()
        env['fetch_one'].side_effect=[{'offering_id':3},{'ok':1}]
        env['fetch_all'].return_value=[{'topic':'Recursion','week_key':'2026-45','kind':'PRACTICE',
                                       'response_count':3,'student_count':1,'mean_percent':81.1}]
        result=env['offering_topic_trajectory'](principal('STUDENT'),3)
        self.assertEqual(result['scope'],'PRIVATE_RELEASED_PRACTICE')
        self.assertEqual(result['rows'][0]['mean_percent'],81.1)
        self.assertIsNone(result['rows'][0]['students'])
        self.assertFalse(result['rows'][0]['suppressed'])
        sql,params=env['fetch_all'].call_args.args
        self.assertIn('qa.STUDENT_ID=?',sql)
        self.assertIn('q.COMPONENT_ID IS NULL',sql)
        self.assertIn("g.GRADING_STATUS='RELEASED'",sql)
        self.assertIn("q.ALLOW_MARK_VIEW='Y'",sql)
        self.assertIn('q.CLOSE_AT<=LOCALTIMESTAMP',sql)
        self.assertEqual(params,(3,7))
        self.assertNotIn('answer',str(result).lower())

    def test_instructor_small_cohort_does_not_get_student_average(self):
        env=sandbox()
        env['fetch_one'].side_effect=[{'offering_id':3},{'ok':1}]
        env['fetch_all'].return_value=[
            {'topic':'Loops','week_key':'2026-45','kind':'GRADED',
             'response_count':9,'student_count':2,'mean_percent':93.5},
            {'topic':'Arrays','week_key':'2026-45','kind':'PRACTICE',
             'response_count':11,'student_count':4,'mean_percent':74.5},
        ]
        result=env['offering_topic_trajectory'](principal('INSTRUCTOR'),3)
        self.assertIsNone(result['rows'][0]['mean_percent'])
        self.assertTrue(result['rows'][0]['suppressed'])
        self.assertIsNone(result['rows'][0]['students'])
        self.assertEqual(result['rows'][1]['mean_percent'],74.5)
        self.assertEqual(result['rows'][1]['students'],4)
        self.assertNotIn('student_id',str(result))
        self.assertNotIn('user_id',str(result))
        sql,params=env['fetch_all'].call_args.args
        self.assertNotIn('qa.STUDENT_ID=?',sql)
        self.assertIn('COUNT(DISTINCT qa.STUDENT_ID)',sql)
        self.assertEqual(params,(3,))

if __name__=='__main__':
    import unittest
    unittest.main()
