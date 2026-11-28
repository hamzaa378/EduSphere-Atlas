"""Offline grade review and delivery contracts; no Oracle/SMTP access."""
import importlib.util
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch
import sys,types,unittest

P=Path(__file__).resolve().parents[2]
class ValidationError(Exception):pass
class BusinessRuleError(Exception):pass
class PermissionDeniedError(Exception):pass
class NotFoundError(Exception):pass
for name in ('core','core.exceptions','database','database.query','database.connection','database.schema'):
    sys.modules.setdefault(name,types.ModuleType(name))
for klass in [ValidationError,BusinessRuleError,PermissionDeniedError,NotFoundError]:
    setattr(sys.modules['core.exceptions'],klass.__name__,klass)
q=sys.modules['database.query'];q.execute=lambda *args:1;q.fetch_one=lambda *args:None;q.fetch_all=lambda *args:[]
sys.modules['database.schema'].object_name=lambda name:name
sys.modules['database.connection'].oracle_transaction=lambda:nullcontext()
for name in ['django','django.conf','django.core','django.core.mail']:
    sys.modules.setdefault(name,types.ModuleType(name))
sys.modules['django.conf'].settings=types.SimpleNamespace(EMAIL_BACKEND='django.core.mail.backends.smtp.EmailBackend')
sys.modules['django.core.mail'].send_mail=lambda **kwargs:1

def load(path,name):
    spec=importlib.util.spec_from_file_location(name,path)
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    return mod
sys.modules.setdefault('quiz',types.ModuleType('quiz'))
sys.modules.setdefault('quiz.services',types.ModuleType('quiz.services'))
sys.modules['quiz.services'].QuizService=types.SimpleNamespace(attempt_result=lambda **kw: {'attempt_id':kw['attempt_id']})
svc=load(P/'grade_appeals'/'services.py','test_phase22_grade_services')
deliv=load(P/'learning'/'delivery.py','test_phase22_notification_delivery')

class User:
    def __init__(self,role,sid=None,iid=None,uid=17):
        self.role=role;self.student_id=sid;self.instructor_id=iid;self.user_id=uid
STUDENT=User('STUDENT',sid=3)
STRANGER=User('STUDENT',sid=99)
INSTRUCTOR=User('INSTRUCTOR',iid=7)
ADMIN=User('ADMIN')
GRADE={'attempt_id':5,'student_id':3,'submitted_at':'2026-11-15','grading_status':'RELEASED',
       'released_at':'2026-11-15','allow_mark_view':'Y','grading_id':41,
       'final_marks':8,'max_marks':10,'offering_id':12,'quiz_id':6}
APPEAL={'appeal_id':8,'attempt_id':5,'student_id':3,'appeal_status':'OPEN'}

class GradeAppealContracts(unittest.TestCase):
    def test_ids_are_strict(self):
        for bad in (None,True,-1,0,'2.0','1 OR 1=1',3.5,2**44):
            with self.subTest(value=bad),self.assertRaises(ValidationError):svc._id(bad)
        self.assertEqual(svc._id('5'),5)
    def test_reason_limits(self):
        for bad in ('short',None,True,'X'*2001):
            with self.subTest(value=str(bad)[:20]),self.assertRaises(ValidationError):svc._text(bad,'Reason',20,2000)
    def test_student_cannot_appeal_other_students_grade(self):
        with patch.object(svc,'_attempt',return_value=GRADE),patch.object(svc,'execute') as write:
            with self.assertRaises(PermissionDeniedError):svc.create(STRANGER,5,'A specific marking concern that needs review.')
            write.assert_not_called()
    def test_student_cannot_appeal_hidden_or_unreleased_grade(self):
        for field,value in [('allow_mark_view','N'),('grading_status','REVIEWED'),('released_at',None),('submitted_at',None)]:
            with self.subTest(field=field),patch.object(svc,'_attempt',return_value={**GRADE,field:value}),patch.object(svc,'execute') as write:
                with self.assertRaises(BusinessRuleError):svc.create(STUDENT,5,'A specific marking concern that needs review.')
                write.assert_not_called()
    def test_grade_appeal_is_stored_and_audited_not_regraded(self):
        with patch.object(svc,'_attempt',return_value=GRADE),patch.object(svc,'fetch_one',side_effect=[{'grading_id':41},None,{'appeal_id':8}]),patch.object(svc,'execute',return_value=1) as write:
            out=svc.create(STUDENT,5,'The question grading rubric may have missed part of my solution.')
        self.assertEqual(out['status'],'OPEN');self.assertFalse(out['grade_changed'])
        self.assertEqual(write.call_count,2)
        self.assertIn('EDU21_GRADE_APPEAL',write.call_args_list[0].args[0])
        self.assertIn('EDU21_APPEAL_EVENT',write.call_args_list[1].args[0])
    def test_duplicate_appeal_rejected(self):
        with patch.object(svc,'_attempt',return_value=GRADE),patch.object(svc,'fetch_one',side_effect=[{'grading_id':41},{'appeal_id':9}]),patch.object(svc,'execute') as write:
            with self.assertRaises(BusinessRuleError):svc.create(STUDENT,5,'I believe two marks were missed on the essay.')
            write.assert_not_called()
    def test_official_visibility_guard_is_reused(self):
        with patch.object(svc,'_attempt',return_value=GRADE),patch.object(sys.modules['quiz.services'].QuizService,'attempt_result',side_effect=PermissionDeniedError('Not visible')),patch.object(svc,'execute') as write:
            with self.assertRaises(PermissionDeniedError):svc.create(STUDENT,5,'A specific marking concern that needs review.')
            write.assert_not_called()
    def test_staff_must_be_assigned(self):
        with patch.object(svc,'fetch_one',return_value=None):
            with self.assertRaises(PermissionDeniedError):svc._staff_access(INSTRUCTOR,12)
        with self.assertRaises(PermissionDeniedError):svc._staff_access(STUDENT,12)
        svc._staff_access(ADMIN,12)
    def test_no_unreviewed_grade_mutations(self):
        with patch.object(svc,'_appeal',return_value=APPEAL),patch.object(svc,'_attempt',return_value=GRADE),patch.object(svc,'_staff_access'),patch.object(svc,'execute',return_value=1) as write,patch.object(svc,'_student_notification'):
            result=svc.review(INSTRUCTOR,8,'UPHELD','Scoring concern confirmed and requires manual correction.')
        self.assertFalse(result['grade_changed']);self.assertTrue(result['requires_separate_amendment'])
        joined=' '.join(c.args[0] for c in write.call_args_list)
        self.assertNotIn('UPDATE QUIZ_GRADING',joined)
        self.assertIn('EDU21_APPEAL_EVENT',joined)
    def test_reviewer_rejects_terminal_appeals(self):
        with patch.object(svc,'_appeal',return_value={**APPEAL,'appeal_status':'REJECTED'}),patch.object(svc,'_attempt',return_value=GRADE),patch.object(svc,'_staff_access'),patch.object(svc,'execute') as write:
            with self.assertRaises(BusinessRuleError):svc.review(INSTRUCTOR,8,'UPHELD','Scoring concern confirmed and requires manual correction.')
            write.assert_not_called()
    def test_reviewer_requires_reasoned_final_decision(self):
        with self.assertRaises(ValidationError):svc.review(INSTRUCTOR,8,'REJECTED','too short')
        with self.assertRaises(ValidationError):svc.review(INSTRUCTOR,8,'HACKED','Reasonable explanation for the review.')
    def test_withdraw_requires_ownership(self):
        with patch.object(svc,'_appeal',return_value=APPEAL),patch.object(svc,'_attempt',return_value=GRADE),patch.object(svc,'execute') as write:
            with self.assertRaises(PermissionDeniedError):svc.withdraw(STRANGER,8)
            write.assert_not_called()
    def test_finalized_appeal_not_withdrawable(self):
        with patch.object(svc,'_appeal',return_value={**APPEAL,'appeal_status':'UPHELD'}),patch.object(svc,'_attempt',return_value=GRADE),patch.object(svc,'execute') as write:
            with self.assertRaises(BusinessRuleError):svc.withdraw(STUDENT,8)
            write.assert_not_called()
    def test_history_is_role_scoped(self):
        with patch.object(svc,'_appeal',return_value=APPEAL),patch.object(svc,'_attempt',return_value=GRADE),patch.object(svc,'fetch_all') as read:
            with self.assertRaises(PermissionDeniedError):svc.history(STRANGER,8)
            read.assert_not_called()

class NotificationDeliveryContracts(unittest.TestCase):
    def test_preferences_strict_boolean(self):
        for bad in ('true',1,None,'Y'):
            with self.subTest(bad=bad),self.assertRaises(ValidationError):deliv.save_preference(STUDENT,bad)
    def test_new_users_are_opted_out(self):
        with patch.object(deliv,'fetch_one',return_value=None):
            self.assertFalse(deliv.get_preference(STUDENT)['email_enabled'])
    def test_opt_out_disables_pending_queue(self):
        with patch.object(deliv,'execute',return_value=1) as write:
            result=deliv.save_preference(STUDENT,False)
        self.assertFalse(result['email_enabled']);self.assertEqual(write.call_count,2)
        self.assertIn('WHERE USER_ID=?',write.call_args_list[-1].args[0])
    def test_queue_requires_explicit_optin_and_active_account(self):
        with patch.object(deliv,'execute',return_value=3) as write:
            self.assertEqual(deliv.queue_eligible_notifications(),3)
        self.assertIn("p.EMAIL_ENABLED='Y'",write.call_args.args[0]);self.assertIn('n.CREATED_AT>=p.UPDATED_AT',write.call_args.args[0])
    def test_email_disabled_by_default(self):
        with patch.dict('os.environ',{'EDUSPHERE_EMAIL_DELIVERY_ENABLED':''}):
            with self.assertRaises(BusinessRuleError):deliv.deliver()
    def test_send_command_limit_validation(self):
        for x in (0,51,'3',True):
            with self.subTest(value=x),self.assertRaises(ValidationError):deliv.deliver(x)

if __name__=='__main__':unittest.main()
