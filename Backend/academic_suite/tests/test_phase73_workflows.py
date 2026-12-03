import unittest,copy
from contextlib import contextmanager
from types import SimpleNamespace as U
from academic_suite import phase73_grades as g,phase73_certification as c,phase73_groups as t
from core.exceptions import BusinessRuleError,PermissionDeniedError,ValidationError
A=U(role='ADMIN',user_id=1,is_authenticated=True)
I=U(role='INSTRUCTOR',user_id=9,instructor_id=9,is_authenticated=True)
S=U(role='STUDENT',user_id=2,student_id=2,is_authenticated=True)
S2=U(role='STUDENT',user_id=3,student_id=3,is_authenticated=True)
S3=U(role='STUDENT',user_id=4,student_id=4,is_authenticated=True)
WHY='Registrar verified records'
class Tx:
    @contextmanager
    def transaction(self):
        old=copy.deepcopy(self.__dict__)
        try:yield
        except Exception:self.__dict__.clear();self.__dict__.update(old);raise
    def audit(self,*args):
        if getattr(self,'fail',False):raise BusinessRuleError('Audit failed')
class Grades(Tx):
    def __init__(self):
        self.l=dict(revision=None,lock_state=None,reason=None,changed_at=None,actor_id=None,open_offerings=0.,unpublished_enrollments=0.,pending_waitlists=0.)
        self.p=dict(calculated_percent=90.,band_count=1.,proposed_grade='A',published_grade=None,lock_state='UNLOCKED',offering_status='CLOSED',enrollment_status='ENROLLED',total_weight=100.,missing_marks=0.,semester_id=1.,offering_id=2.,course_code='C1',student_id=2.,approved_grade=None,approved_at=None)
    def term(self,term):return self.l
    def publication(self,e):return self.p
    def lock_enrollment(self,e):return {'enrollment_id':e}
    def reconciliation(self,user,offering,e):return dict(ready=True,blockers=[],weighted_percent=str(self.p['calculated_percent']),proposed_grade=self.p['proposed_grade'])
    def change_lock(self,term,rev,state,actor,reason):self.l.update(revision=rev+1,lock_state=state,actor_id=actor,reason=reason)
    def approve(self,e,pct,grade,actor,reason):self.p.update(published_grade=grade,approved_grade=grade);self.audit()
class GradeTests(unittest.TestCase):
    def setUp(self):self.r=Grades()
    def lock(self,**kw):return g.change_lock(A,1,dict(dict(expected_revision=0,confirm=True,lock_state='LOCKED',reason=WHY),**kw),self.r)
    def approve(self,who=A,**kw):return g.approve(who,1,dict(dict(confirm=True,expected_percent='90',expected_grade='A',reason=WHY),**kw),self.r)
    def test_lock(self):self.assertEqual(self.lock()['lock_state'],'LOCKED');self.assertEqual(self.lock(expected_revision=1,lock_state='UNLOCKED')['revision'],2)
    def test_lock_blockers(self):
        for f in ('open_offerings','unpublished_enrollments','pending_waitlists'):
            self.r.l[f]=1.
            with self.assertRaises(BusinessRuleError):self.lock()
            self.r.l[f]=0.
    def test_stale(self):
        self.lock()
        with self.assertRaises(BusinessRuleError):self.lock()
    def test_publish(self):self.assertEqual(self.approve()['published_grade'],'A')
    def test_unauthorized(self):
        with self.assertRaises(PermissionDeniedError):self.approve(I)
    def test_stale_preview(self):
        with self.assertRaises(BusinessRuleError):self.approve(expected_percent='91')
    def test_ambiguous(self):
        self.r.p['band_count']=2.
        with self.assertRaises(BusinessRuleError):self.approve()
    def test_publish_rollback(self):
        self.r.fail=True
        with self.assertRaises(BusinessRuleError):self.approve()
        self.assertIsNone(self.r.p['published_grade'])
class Cert(Tx):
    def __init__(self):self.c=[];self.b=[];self.state='LOCKED';self.holds=0;self.gp='8';self.fail=False
    def serialize(self):pass
    def lock_student_and_program(self,s):pass
    def program(self,p,lock=False):return True
    def cohort(self,p,b):return self.b[-1] if self.b else None
    def insert_cohort(self,p,b,r,v,a,reason):self.b.append(dict(revision=r,policy_revision=v,reason=reason))
    def policy_revision(self,p,r):return dict(revision=r,repeat_policy='HIGHEST_GRADE',pass_point='5',target_credits='3',required_count=1,reason=WHY) if r==1 else None
    def requirements(self,p,r):return [dict(program_id=1,course_id=2,course_code='C1',course_name='Course')]
    def student(self,s):return dict(student_id=s,program_id=1,batch='2026')
    def profile(self,s):return dict(student_id=s,admission_no='X',student_name='Example',program_name='CS')
    def published(self,s):return [dict(enrollment_id=10.,course_id=2.,semester_id=1.,course_code='C1',course_name='Course',semester_name='Term',academic_year='2026',section_code='A',grade_code='A',published_at='2026-11-01',enrollment_status='COMPLETED',credits='3',grade_point=self.gp)]
    def enrollment_readiness(self,s):return [dict(enrollment_id=10.,enrollment_status='COMPLETED',published_grade='A',lock_state=self.state)]
    def active_hold_count(self,s):return self.holds
    def waiting(self,s):return 0
    def latest_certificate(self,s):return self.c[-1] if self.c else None
    def insert_certificate(self,s,r,state,raw,digest,a,reason):self.c.append(dict(revision=r,cert_state=state,snapshot_json=raw,snapshot_sha256=digest,actor_id=a,reason=reason,issued_at='2026-11-01'))
class CertTests(unittest.TestCase):
    def setUp(self):
        self.r=Cert();c.bind_cohort(A,1,'2026',dict(confirm=True,expected_revision=0,policy_revision=1,reason=WHY),self.r)
    def issue(self,**kw):
        p=c.preview(A,2,self.r)
        return c.issue(A,2,dict(dict(confirm=True,expected_revision=p['current_revision'],expected_sha256=p['sha256'],grant_academic_clearance=True,reason=WHY),**kw),self.r)
    def test_gpa(self):
        d=self.issue()['snapshot'];self.assertEqual(d['cgpa'],'8.00');self.assertEqual(d['semester_gpa'][0]['sgpa'],'8.00');self.assertEqual(d['earned_credits'],'3');self.assertTrue(d['academic_clearance_granted'])
    def test_unlocked(self):
        self.r.state='UNLOCKED'
        with self.assertRaises(BusinessRuleError):self.issue()
    def test_hold(self):
        self.r.holds=1
        with self.assertRaises(BusinessRuleError):self.issue()
        self.assertFalse(self.issue(grant_academic_clearance=False)['snapshot']['academic_clearance_granted'])
    def test_stale(self):
        with self.assertRaises(BusinessRuleError):self.issue(expected_sha256='0'*64)
    def test_revoke(self):
        self.issue();d=c.revoke(A,2,dict(confirm=True,expected_revision=1,reason=WHY),self.r);self.assertEqual(d['state'],'REVOKED');self.assertEqual(len(self.r.c),2)
    def test_private(self):
        self.issue();self.assertIsNone(c.cert_state(S,None,self.r)['reason'])
        with self.assertRaises(PermissionDeniedError):c.cert_state(S,3,self.r)
    def test_corrupt(self):
        self.issue();self.r.c[-1]['snapshot_json']='{}'
        with self.assertRaises(BusinessRuleError):c.cert_state(A,2,self.r)
class Group(Tx):
    def __init__(self):self.m=[];self.r=None;self.c=[];self.subs={};self.fail_on=None;self.a=dict(offering_id=1,component_id=2,submission_mode='ANY',web_project_mode='N',allow_resubmission='N');self.open=True
    def lock_assignment(self,a):pass
    def serialize(self):pass
    def lock_team(self,t):pass
    def owns(self,i,o):return i==9 and o==1
    def assignment(self,a):return self.a if a==2 else None
    def access(self,s,o,w):return s in (2,3,4) and o==1
    def open_offering(self,o):return self.open
    def member_exists(self,a,s):return s in self.m
    def prior_submission(self,a,s):return self.subs.get(s,0)
    def create(self,a,o,n,m,actor):self.m=m;return 1
    def team(self,t):return dict(team_id=1,assignment_id=2,offering_id=1,team_name='G',team_status='OPEN') if self.m and t==1 else None
    def members(self,t):return [dict(student_id=s,student_name=str(s)) for s in self.m]
    def revision(self,t):return self.r
    def consents(self,t):return self.c
    def insert_revision(self,t,a,b):self.r=dict(revision_id=1,project_text=b)
    def insert_consent(self,t,s,r,a):self.c.append(dict(student_id=s,revision_id=r,submission_id=None))
    def submit(self,a,s,b):
        if s==self.fail_on:raise BusinessRuleError('submit failed')
        self.subs[s]=s+100;return s+100
    def link(self,t,s,sub):next(x for x in self.c if x['student_id']==s)['submission_id']=sub
class GroupTests(unittest.TestCase):
    def setUp(self):self.r=Group();t.create_group(I,1,dict(assignment_id=2,team_name='G',member_ids=[2,3],confirm=True),self.r)
    def propose(self):return t.propose(S,1,dict(project_text='Final text',confirm=True),self.r)
    def consent(self,u):return t.consent(u,1,dict(revision_id=1,confirm=True),self.r)
    def test_finalize(self):
        self.propose();self.assertFalse(self.consent(S)['finalized']);self.assertEqual(self.r.subs,{});self.assertTrue(self.consent(S2)['finalized']);self.assertEqual(len(self.r.subs),2);self.assertTrue(self.consent(S2)['finalized'])
    def test_nonmember(self):
        with self.assertRaises(PermissionDeniedError):t.group_detail(S3,1,self.r)
    def test_proposal_immutable(self):
        self.propose()
        with self.assertRaises(BusinessRuleError):self.propose()
    def test_rollback(self):
        self.propose();self.consent(S);self.r.fail_on=3
        with self.assertRaises(BusinessRuleError):self.consent(S2)
        self.assertEqual(self.r.subs,{});self.assertEqual(len(self.r.c),1)
    def test_closed(self):
        self.propose();self.r.open=False
        with self.assertRaises(BusinessRuleError):self.consent(S)
    def test_duplicate_team(self):
        with self.assertRaises(BusinessRuleError):t.create_group(I,1,dict(assignment_id=2,team_name='H',member_ids=[2,4],confirm=True),self.r)
if __name__=='__main__':unittest.main()
