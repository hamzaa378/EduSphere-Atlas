"""Portable tests of batched planning query contracts; not Oracle execution."""
from datetime import datetime, timedelta
from decimal import Decimal
from unittest import TestCase
from zoneinfo import ZoneInfo
from test_phase3_insights import sandbox, principal, ValidationError


def assignment(oid, rank, identifier=None):
    return dict(offering_id=oid, course_rank=rank, assignment_id=identifier or oid*1000+rank,
                assignment_title='Work', course_code='CS', due_date=datetime(2026,12,20),
                class_due_date=datetime(2026,12,19), is_practice='Y', submissions=0)


def quiz(oid, rank, **changes):
    now = datetime.now(ZoneInfo('Asia/Kolkata'))
    return dict(dict(offering_id=oid, course_rank=rank, quiz_id=oid*1000+rank, quiz_title='Quiz',
                     course_code='CS', open_at=now-timedelta(days=20), close_at=now+timedelta(days=1),
                     max_attempts=3, completed=0, started=0, is_practice='Y'), **changes)


class BatchedPlanning(TestCase):
    def setUp(self):
        self.e = sandbox()
        self.e['MAX_RECOMMENDED_COURSES'] = self.e['MAX_RECOMMENDATIONS'] = 12
        self.e['_course_ids'] = lambda *args: [3, 4]
        self.q = self.e['fetch_all']

    def test_schedule_constant_query_count_and_bound_scope(self):
        self.e['_course_ids'] = lambda *args: list(range(1,102))
        self.e['settings'].EDU69_INSTITUTIONAL_ENABLED = True
        self.e['settings'].EDU75_FINAL_WORKFLOWS_ENABLED = True
        self.q.side_effect = [[assignment(1,1), assignment(100,1)], [], []]
        out = self.e['schedule'](principal('STUDENT'))
        self.assertTrue(out['truncated'])
        self.assertEqual([e['offering_id'] for e in out['events']], [100,1])
        self.assertEqual(self.q.call_count, 3)
        self.assertEqual(self.q.call_args_list[0].args[1], (7,*range(1,101)))
        for call in self.q.call_args_list:
            sql, params = call.args
            self.assertEqual(sql.count('?'), len(params))
            self.assertIn('PARTITION BY co.OFFERING_ID',sql)
            self.assertIn('COURSE_RANK <= 151',sql)
        self.assertIn("GRANT_STATE='GRANTED'", self.q.call_args_list[0].args[0])
        self.assertTrue(out['events'][0]['individual_extension'])

    def test_per_course_overflow_and_global_cap(self):
        self.q.side_effect = [[assignment(3,i) for i in range(1,152)] + [assignment(4,1)], [], []]
        out = self.e['schedule'](principal('STUDENT'))
        self.assertTrue(out['truncated']); self.assertEqual(len(out['events']),151)
        self.assertNotIn('ASSIGNMENT:3151', {x['id'] for x in out['events']})
        self.assertIn('ASSIGNMENT:4001', {x['id'] for x in out['events']})
        self.q.side_effect = [[assignment(o,i) for o in (3,4) for i in range(1,151)],[],[]]
        out = self.e['schedule'](principal('STUDENT'))
        self.assertEqual(len(out['events']),250); self.assertTrue(out['truncated'])

    def test_quiz_window_and_exam_time(self):
        exam = dict(offering_id=3, course_rank=1, exam_id=9, exam_title='Exam', course_code='CS',
                    exam_date=datetime(2026,12,20), start_time='09:30')
        self.q.side_effect = [[], [quiz(4,1)], [exam, dict(exam, course_rank=2, exam_id=10, start_time=None)]]
        out = self.e['schedule'](principal('STUDENT'))
        events = {e['id']:e for e in out['events']}
        self.assertNotIn('QUIZ_OPEN:4001',events); self.assertIn('QUIZ_CLOSE:4001',events)
        self.assertEqual(events['EXAM:9']['at'],'2026-12-20T09:30:00+05:30')
        self.assertTrue(events['EXAM:10']['all_day'])

    def test_no_courses_no_activity_queries(self):
        self.e['_course_ids'] = lambda *args: []
        self.assertEqual(self.e['schedule'](principal('STUDENT'))['events'],[])
        self.assertEqual(self.e['practice_recommendations'](principal('STUDENT'))['recommendations'],[])
        self.q.assert_not_called()

    def test_foreign_and_duplicate_rank_rejected(self):
        for rows in ([assignment(5,1)], [assignment(3,1)]*2, [assignment(3,152)], [assignment(3,0)]):
            self.q.side_effect = [rows, [], []]
            with self.assertRaises(ValidationError): self.e['schedule'](principal('STUDENT'))

    def test_recommendations_two_queries_with_scope_and_priority(self):
        self.e['settings'].EDU69_INSTITUTIONAL_ENABLED = True
        self.q.side_effect = [[quiz(3,1, completed=3), quiz(4,1, started=1), quiz(3,2)],
                              [assignment(3,1), dict(assignment(4,1),submissions=2)]]
        out = self.e['practice_recommendations'](principal('STUDENT'))['recommendations']
        self.assertEqual([(e['type'],e['offering_id']) for e in out], [('QUIZ',4),('QUIZ',3),('ASSIGNMENT',3)])
        self.assertEqual(self.q.call_count,2)
        for call in self.q.call_args_list:
            sql, params = call.args
            self.assertEqual(params,(7,7,3,4));self.assertEqual(sql.count('?'),len(params))
            self.assertIn('COURSE_RANK <= 40',sql)
            self.assertIn('COMPONENT_ID IS NULL',sql)
        self.assertNotIn('course_rank',str(out))

    def test_distinct_enrollment_scope(self):
        self.q.return_value=[{'offering_id':3},{'offering_id':4}]
        self.assertEqual(sandbox()['_course_ids'](principal('STUDENT')),[])
        e=sandbox();e['fetch_all'].return_value=self.q.return_value
        self.assertEqual(e['_course_ids'](principal('STUDENT')),[3,4])
        self.assertIn('SELECT DISTINCT OFFERING_ID', e['fetch_all'].call_args.args[0])

    def test_oracle_numeric_id_and_rank(self):
        check = self.e['_ranked_course_rows']
        row = dict(assignment(3,1), offering_id=Decimal('3.0'), course_rank=Decimal('1.0'))
        self.assertEqual(check([row], (3,4), 150), ([row], False))
        for bad in (Decimal('1.5'), float('inf'), float('nan'), True, '1', None):
            with self.subTest(bad=bad), self.assertRaises(ValidationError):
                check([dict(row, course_rank=bad)], (3,4), 150)
