from decimal import Decimal
from unittest import TestCase
from unittest.mock import patch
from test_phase18_learning_contracts import svc, STUDENT, TEACHER

class Preview5ADashboard(TestCase):
    def test_student_only(self):
        with patch.object(svc,'fetch_all') as fetch:
            with self.assertRaises(svc.PermissionDeniedError):svc.dashboard(TEACHER)
            fetch.assert_not_called()

    def test_cap_detects_truncation_and_scopes_query(self):
        rows=[dict(offering_id=i+1,total_lessons=2,completed_lessons=1) for i in range(101)]
        with patch.object(svc,'fetch_all',return_value=rows) as fetch:
            result=svc.dashboard(STUDENT)
        self.assertEqual(len(result['courses']),100)
        self.assertEqual(result['total_courses'],100)
        self.assertTrue(result['truncated'])
        sql,params=fetch.call_args.args
        self.assertIn('FETCH FIRST 101 ROWS ONLY',sql)
        self.assertIn('ORDER BY c.COURSE_CODE, co.OFFERING_ID',sql)
        self.assertIn("e.ENROLLMENT_STATUS='ENROLLED'",sql)
        self.assertEqual(params,(STUDENT.student_id,))

    def test_exact_limit_is_complete(self):
        with patch.object(svc,'fetch_all',return_value=[dict(offering_id=i+1,total_lessons=0,completed_lessons=0) for i in range(100)]):
            result=svc.dashboard(STUDENT)
        self.assertFalse(result['truncated'])

    def test_empty_report_is_distinct_from_truncation(self):
        with patch.object(svc,'fetch_all',return_value=[]):
            self.assertEqual(svc.dashboard(STUDENT),dict(courses=[],total_courses=0,truncated=False))

    def test_count_normalization(self):
        with patch.object(svc,'fetch_all',return_value=[dict(total_lessons=Decimal('3'),completed_lessons=Decimal('2'))]):
            row=svc.dashboard(STUDENT)['courses'][0]
        self.assertEqual(row['completion_percent'],67)
        self.assertIs(type(row['total_lessons']),int)
        self.assertIs(type(row['completed_lessons']),int)

    def test_inconsistent_counts_fail_closed(self):
        for total,done in [(1,2),(-1,0),(2,-1)]:
            with self.subTest(total=total,done=done),patch.object(svc,'fetch_all',return_value=[dict(total_lessons=total,completed_lessons=done)]):
                with self.assertRaises(svc.BusinessRuleError):svc.dashboard(STUDENT)
