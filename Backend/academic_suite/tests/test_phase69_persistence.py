import unittest,copy
from datetime import datetime
from contextlib import contextmanager
from types import SimpleNamespace as U
from academic_suite.phase68_extensions import state,grant,effective_due
from academic_suite.phase69_policy import admin_policy,report
from core.exceptions import BusinessRuleError,ValidationError,PermissionDeniedError,NotFoundError
A=U(role='ADMIN',user_id=1,is_authenticated=True)
S=U(role='STUDENT',user_id=2,student_id=5,is_authenticated=True)
I=U(role='INSTRUCTOR',user_id=3,is_authenticated=True)
class Repo:
    def __init__(self):
        self.rows=[];self.policies=[];self.logs=[];self.fail=False;self.status='OPEN';self.student=5
    @contextmanager
    def transaction(self):
        snapshot=copy.deepcopy((self.rows,self.policies,self.logs))
        try:yield
        except Exception:self.rows,self.policies,self.logs=snapshot;raise
    def context(self,aid,lock=False):
        return dict(offering_id=4.,due_local='2026-12-10T10:00:00.000000',term_end='2026-12-31',now_local='2026-12-01T10:00:00.000000',offering_status=self.status) if aid==3 else None
    def enrolled(self,sid,oid,lock=False):return sid==self.student and oid==4
    def latest(self,a,s):return self.rows[-1] if self.rows else None
    def insert(self,a,s,r,d,reason,actor):self.rows.append(dict(revision=float(r),due_local=d,reason=reason))
    def audit(self,*args):
        if self.fail:raise BusinessRuleError('audit failure')
        self.logs.append(args)
    def program(self,p,lock=False):return p==8
    def latest_policy(self,p):return self.policies[-1] if self.policies else None
    def requirements(self,p,r):return self.policies[r-1]['items']
    def valid_courses(self,p,ids):return set(ids)<={10,11}
    def insert_policy(self,p,r,m,g,c,reason,actor,ids):self.policies.append(dict(revision=float(r),repeat_policy=m,pass_point=g,target_credits=c,reason=reason,required_count=float(len(ids)),items=[dict(course_id=float(i),program_id=8.,course_code=f'C{i}',course_name=f'Course {i}') for i in ids]))
    def student_program(self,s):return 8. if s==5 else None
class ExtensionTests(unittest.TestCase):
    def setUp(self):self.repo=Repo()
    def grant(self,who=A,**changes):return grant(who,3,5,dict({'expected_revision':0,'confirm':True,'new_due_local':'2026-12-15T12:00:00.000000','reason':'Approved student extension'},**changes),self.repo)
    def test_save_and_repeat(self):
        self.assertEqual(self.grant()['revision'],1)
        d=self.grant(expected_revision=1,new_due_local='2026-12-20T12:00:00.000000');self.assertEqual(d['revision'],2);self.assertEqual(len(self.repo.rows),2)
    def test_stale(self):
        self.grant()
        with self.assertRaises(BusinessRuleError):self.grant()
    def test_only_admin(self):
        for u in (S,I):
            with self.assertRaises(PermissionDeniedError):self.grant(u)
    def test_missing_enrollment(self):
        self.repo.student=6
        with self.assertRaises(NotFoundError):self.grant()
    def test_closed(self):
        self.repo.status='CLOSED'
        with self.assertRaises(ValidationError):self.grant()
    def test_bad_dates(self):
        for d in ('2026-12-09T10:00:00.000000','2027-01-01T12:00:00.000000','invalid'):
            with self.assertRaises(ValidationError):self.grant(new_due_local=d)
    def test_bad_confirm(self):
        with self.assertRaises(ValidationError):self.grant(confirm=1)
    def test_rollback(self):
        self.repo.fail=True
        with self.assertRaises(BusinessRuleError):self.grant()
        self.assertFalse(self.repo.rows)
    def test_effective_max(self):
        base=datetime(2026,12,15);self.assertEqual(effective_due(base,datetime(2026,12,10)),base);self.assertEqual(effective_due(base,None),base)
    def test_student_private(self):
        self.grant();self.assertNotIn('reason',state(S,3,5,self.repo)[0])
        with self.assertRaises(PermissionDeniedError):state(S,3,6,self.repo)
class PolicyTests(unittest.TestCase):
    def setUp(self):self.repo=Repo()
    def save(self,who=A,**changes):return admin_policy(who,8,self.repo,dict({'expected_revision':0,'confirm':True,'repeat_policy':'HIGHEST_GRADE','pass_point':'3','target_credits':'3','required_course_ids':[10],'reason':'Approved curriculum policy'},**changes))
    def test_save(self):
        self.assertEqual(self.save()['revision'],1);self.assertEqual(self.save(expected_revision=1,required_course_ids=[11])['revision'],2);self.assertEqual(len(self.repo.policies),2)
    def test_missing(self):self.assertFalse(admin_policy(A,8,self.repo)['configured'])
    def test_stale(self):
        self.save()
        with self.assertRaises(BusinessRuleError):self.save()
    def test_foreign_course(self):
        with self.assertRaises(ValidationError):self.save(required_course_ids=[12])
    def test_bad_policy(self):
        for fields in ({'required_course_ids':[10,10]},{'pass_point':True},{'target_credits':0},{'repeat_policy':'ALL'},{'reason':'short'},{'confirm':False}):
            with self.assertRaises(ValidationError):self.save(**fields)
    def test_admin_only(self):
        with self.assertRaises(PermissionDeniedError):self.save(S)
    def test_report(self):
        self.save();r=report(S,None,self.repo,lambda u,s:{'records':[dict(enrollment_id=2,course_id=10,semester_id=1,grade_point='4',credits='3',enrollment_status='COMPLETED',course_code='C10',grade_code='A')]});self.assertTrue(r['report']['scenario_targets_met']);self.assertFalse(r['official']);self.assertNotIn('reason',r['policy'])
    def test_student_cannot_target(self):
        with self.assertRaises(PermissionDeniedError):report(S,5,self.repo,lambda *a:None)
    def test_unconfigured_report(self):self.assertIsNone(report(S,None,self.repo,lambda *a:None)['report'])
    def test_rollback(self):
        self.repo.fail=True
        with self.assertRaises(BusinessRuleError):self.save()
        self.assertFalse(self.repo.policies)
    def test_missing_requirements(self):
        self.save();self.repo.policies[0]['items']=[]
        with self.assertRaises(BusinessRuleError):admin_policy(A,8,self.repo)
    def test_changed_course(self):
        self.save();self.repo.policies[0]['items'][0]['program_id']=9
        with self.assertRaises(BusinessRuleError):admin_policy(A,8,self.repo)
