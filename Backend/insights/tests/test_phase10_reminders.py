"""Opt-in reminders: no network, no SMTP, and no Oracle required."""
import ast
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock
from zoneinfo import ZoneInfo

SOURCE=Path(__file__).resolve().parents[1]/'reminders.py'
TREE=ast.parse(SOURCE.read_text('utf-8'))
FUNCTIONS=[x for x in TREE.body if isinstance(x,ast.FunctionDef)]
class PermissionDeniedError(Exception):pass
class BusinessRuleError(Exception):pass

def env():
    data={'settings':SimpleNamespace(TIME_ZONE='Asia/Kolkata'),
          'ZoneInfo':ZoneInfo,'datetime':datetime,'timedelta':timedelta,
          'PermissionDeniedError':PermissionDeniedError,'BusinessRuleError':BusinessRuleError,
          'fetch_one':Mock(), 'execute':Mock(return_value=1),
          'object_name':lambda x:'EDUSPHERE_OWNER.'+x,
          'atomic_oracle':lambda f:f}
    compiled=[]
    for fn in FUNCTIONS:
        fn.decorator_list=[]
        compiled.append(fn)
    exec(compile(ast.fix_missing_locations(ast.Module(body=compiled,type_ignores=[])),str(SOURCE),'exec'),data)
    return data

class ReminderTests(TestCase):
    def test_student_opt_in_only_and_self_only(self):
        e=env();e['fetch_one'].return_value={'reminder_email_opt_in':'Y'}
        student=SimpleNamespace(role='STUDENT',user_id=41)
        self.assertTrue(e['preference'](student)['email_opt_in'])
        self.assertEqual(e['fetch_one'].call_args.args[1],(41,))
        e['set_preference'](student,False)
        self.assertEqual(e['execute'].call_args.args[1],('N',41))
        self.assertIn('USER_ID=?',e['execute'].call_args.args[0])
        self.assertIn("ROLE='STUDENT'",e['execute'].call_args.args[0])
        for role in ('INSTRUCTOR','ADMIN'):
            p=SimpleNamespace(role=role,user_id=41)
            with self.assertRaises(PermissionDeniedError):e['preference'](p)
            with self.assertRaises(PermissionDeniedError):e['set_preference'](p,True)

    def test_preference_rejects_strings_and_missing_user(self):
        e=env();p=SimpleNamespace(role='STUDENT',user_id=5)
        for flag in ('Y','true',1,None):
            with self.subTest(flag=flag),self.assertRaises(BusinessRuleError):e['set_preference'](p,flag)
        e['execute'].return_value=0
        with self.assertRaises(PermissionDeniedError):e['set_preference'](p,True)
        e['fetch_one'].return_value=None
        with self.assertRaises(PermissionDeniedError):e['preference'](p)

    def test_only_real_deadlines_within_next_24_hours(self):
        e=env();zone=ZoneInfo('Asia/Kolkata');now=datetime(2026,11,8,12,0,tzinfo=zone)
        events=[
            {'kind':'ASSIGNMENT','at':(now+timedelta(hours=3)).isoformat(),'title':'Lab','course_code':'CSE'},
            {'kind':'QUIZ_CLOSE','at':(now+timedelta(hours=20)).isoformat(),'title':'Practice','course_code':'CSE'},
            {'kind':'QUIZ_OPEN','at':(now+timedelta(hours=2)).isoformat(),'title':'Opening','course_code':'CSE'},
            {'kind':'EXAM','at':(now+timedelta(hours=25)).isoformat(),'title':'Later','course_code':'CSE'},
            {'kind':'ASSIGNMENT','at':(now-timedelta(hours=1)).isoformat(),'title':'Expired','course_code':'CSE'},
            {'kind':'ASSIGNMENT','at':'invalid','title':'Bad','course_code':'CSE'},
        ]
        due=e['due_in_next_day'](events,now=now)
        self.assertEqual(len(due),2)
        self.assertEqual([r['kind'] for r in due],['ASSIGNMENT','QUIZ_CLOSE'])
        text=e['format_digest'](due)
        self.assertIn('Lab',text)
        self.assertNotIn('Opening',text)
        self.assertNotIn('answer key',text)

    def test_mail_subject_injection_not_possible_through_course_titles(self):
        e=env();now=datetime(2026,11,8,12,tzinfo=ZoneInfo('Asia/Kolkata'))
        due=e['due_in_next_day']([{'kind':'EXAM','at':now.isoformat(),
            'title':'Exam\nBCC: bad@example.com','course_code':'CSE\nNew'}],now=now)
        self.assertEqual(len(due),1)
        self.assertNotIn('\n',due[0]['title'])
        self.assertNotIn('\n',due[0]['course'])

if __name__=='__main__':
    import unittest
    unittest.main()
