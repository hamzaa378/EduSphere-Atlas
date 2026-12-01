"""Offline contract/security tests; do not need Django or Oracle installation."""
import ast
from datetime import datetime, timedelta, time
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock
from zoneinfo import ZoneInfo

SOURCE = Path(__file__).resolve().parents[1] / 'services.py'
TREE = ast.parse(SOURCE.read_text(encoding='utf-8'))
FUNCS = [x for x in TREE.body if isinstance(x, ast.FunctionDef)]

class ValidationError(Exception): pass
class NotFoundError(Exception): pass
class PermissionDeniedError(Exception): pass


def sandbox():
    env = dict(datetime=datetime,timedelta=timedelta, time=time, ZoneInfo=ZoneInfo,
        settings=SimpleNamespace(TIME_ZONE='Asia/Kolkata'),
        ValidationError=ValidationError,NotFoundError=NotFoundError,
        PermissionDeniedError=PermissionDeniedError,
        object_name=lambda n:'EDUSPHERE_OWNER.'+n,
        fetch_one=Mock(),fetch_all=Mock(return_value=[]),
        MAX_SCHEDULE_ITEMS=250, MAX_AUDIT_ATTEMPTS=100)
    exec(compile(ast.Module(body=FUNCS,type_ignores=[]),str(SOURCE),'exec'),env)
    return env


def principal(role, sid=7, iid=9):
    return SimpleNamespace(role=role,student_id=sid,instructor_id=iid)


class Phase3ValidationTests(TestCase):
    def test_course_ids_reject_bad_values(self):
        env=sandbox()
        for value in (None,'',0,'0','2.1','-2','x',True,999999999999):
            with self.subTest(value=value),self.assertRaises(ValidationError):
                env['_positive_id'](value)
        self.assertEqual(env['_positive_id']('3'),3)

    def test_scope_denies_non_course_instructor(self):
        env=sandbox();env['fetch_one'].side_effect=[{'offering_id':3},None]
        with self.assertRaises(PermissionDeniedError):env['_access'](principal('INSTRUCTOR'),3)
        self.assertEqual(env['fetch_one'].call_count,2)
        self.assertIn('OFFERING_INSTRUCTOR',env['fetch_one'].call_args.args[0])
        self.assertEqual(env['fetch_one'].call_args.args[1],(3,9))

    def test_scope_denies_non_enrolled_student(self):
        env=sandbox();env['fetch_one'].side_effect=[{'offering_id':3},None]
        with self.assertRaises(PermissionDeniedError):env['_access'](principal('STUDENT'),3)
        self.assertIn('ENROLLMENT_STATUS',env['fetch_one'].call_args.args[0])
        self.assertEqual(env['fetch_one'].call_args.args[1],(3,7))

    def test_instructor_cannot_enumerate_all_student_courses(self):
        env=sandbox()
        with self.assertRaises(ValidationError):env['_course_ids'](principal('INSTRUCTOR'))
        env['fetch_one'].assert_not_called();env['fetch_all'].assert_not_called()

    def test_student_scope_is_derived_from_database(self):
        env=sandbox();env['fetch_all'].return_value=[{'offering_id':3},{'offering_id':4}]
        ids=env['_course_ids'](principal('STUDENT'))
        self.assertEqual(ids,[3,4]);self.assertIn('ENROLLED',env['fetch_all'].call_args.args[0])
        self.assertEqual(env['fetch_all'].call_args.args[1],(7,))

    def test_admin_can_access_a_real_offering(self):
        env=sandbox();env['fetch_one'].return_value={'offering_id':3}
        self.assertEqual(env['_access'](principal('ADMIN'),3),3)

    def test_instructor_only_reports_reject_student_before_sql(self):
        env=sandbox()
        for method in (env['offering_analytics'],env['offering_integrity']):
            with self.assertRaises(PermissionDeniedError):method(principal('STUDENT'),3)
        env['fetch_all'].assert_not_called();env['fetch_one'].assert_not_called()

    def test_iso_timestamp_is_timezone_aware(self):
        env=sandbox()
        self.assertEqual(env['_iso'](datetime(2026,11,9,9,30)),'2026-11-09T09:30:00+05:30')

    def test_stale_quiz_open_is_not_added_when_close_is_upcoming(self):
        env=sandbox()
        now=datetime.now(ZoneInfo('Asia/Kolkata'))
        self.assertFalse(env['_in_window'](now-timedelta(days=60)))
        self.assertTrue(env['_in_window'](now+timedelta(days=3)))

    def test_analytics_are_aggregates_and_read_only(self):
        env=sandbox();env['fetch_one'].side_effect=[
            {'offering_id':3},{'ok':1}, {'total':3},
            {'assignments':2,'submission_versions':4,'participating_students':2},
            {'quizzes':1,'submitted_attempts':3,'graded_attempts':3,'avg_attempt_percent':75},
            {'recorded':6,'attended':4,'absent':2},
        ]
        out=env['offering_analytics'](principal('INSTRUCTOR'),3)
        self.assertEqual(out['attendance_present_or_late_percent'],66.67)
        self.assertEqual(out['average_quiz_attempt_percent'],75.0)
        self.assertEqual(out['submission_versions'],4)
        self.assertFalse('student_name' in out)
        self.assertFalse(any('UPDATE ' in x.args[0] or 'STUDENT_MARK' in x.args[0] for x in env['fetch_one'].call_args_list))

    def test_integrity_is_scoped_and_never_returns_answer_material(self):
        env=sandbox();env['fetch_one'].side_effect=[{'offering_id':3},{'ok':1}]
        env['fetch_all'].return_value=[{'attempt_id':2,'quiz_id':165,'quiz_title':'Practice','student_username':'test',
            'attempt_no':1,'started_at':datetime(2026,11,3,9),'submitted_at':None,
            'tab_hidden':2,'paste_blocked':1,'heartbeats':4}]
        out=env['offering_integrity'](principal('INSTRUCTOR'),3)
        self.assertEqual(out['attempts'][0]['paste_blocked'],1)
        self.assertIsNone(out['attempts'][0]['submitted_at'])
        for forbidden in ('answer','source_code','test_cases','expected_output','correct_option'):
            self.assertNotIn(forbidden,str(out['attempts'][0]))
        sql,params=env['fetch_all'].call_args.args
        self.assertIn('OFFERING_ID',sql)
        self.assertEqual(params,(3,))

    def test_schedule_only_loads_authorized_courses_and_never_returns_answers(self):
        env=sandbox();env['_course_ids']=lambda p,offering_id=None:[3]
        env['fetch_all'].side_effect=[
            [{'assignment_id':28,'assignment_title':'Practice','due_date':datetime(2026,11,9,15),
              'course_code':'CS101','offering_id':3,'course_rank':1,'is_practice':'Y'}],
            [],[],
        ]
        result=env['schedule'](principal('STUDENT'))
        self.assertEqual(result['events'][0]['title'],'Practice')
        self.assertTrue(result['events'][0]['is_practice'])
        self.assertEqual(result['events'][0]['at'],'2026-11-09T15:00:00+05:30')
        self.assertFalse(result['truncated'])
        self.assertNotIn('answer_key',str(result))
        for call in env['fetch_all'].call_args_list:
            self.assertEqual(call.args[1],(3,))
