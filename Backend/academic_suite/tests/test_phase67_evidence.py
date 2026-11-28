import unittest,copy
from contextlib import contextmanager
from types import SimpleNamespace as U
from academic_suite.phase67_evidence import submit,review,versions
from core.exceptions import BusinessRuleError,NotFoundError,PermissionDeniedError,ValidationError
S=U(role='STUDENT',student_id=5,user_id=10,is_authenticated=True)
I=U(role='INSTRUCTOR',instructor_id=7,user_id=20,is_authenticated=True)
A=U(role='ADMIN',user_id=30,is_authenticated=True)
class Repo:
    def __init__(self):self.p=dict(student_id=5.,semester_id=2.,supervisor_id=7.,revision=1.,status='ACTIVE');self.ms=[dict(milestone_no=1.,status='PENDING')];self.rows=[];self.logs=[];self.fail=False
    @contextmanager
    def transaction(self):
        old=copy.deepcopy((self.p,self.rows,self.logs));self.locked=False
        try:yield
        except Exception:self.p,self.rows,self.logs=old;raise
    def project(self,s,t,lock=False):self.locked=lock;return self.p if (s,t)==(5,2) else None
    def milestones(self,*args):return self.ms
    def evidence(self,*args):assert self.locked;return self.rows
    def insert_evidence(self,s,t,m,v,b,u):assert self.locked;self.rows.append(dict(version_no=v,body=b,status='SUBMITTED',feedback=None,submitted_at='now',reviewed_at=None))
    def review_evidence(self,s,t,m,v,status,f,u):assert self.locked;self.rows[-1].update(status=status,feedback=f,reviewed_at='now')
    def bump(self,s,t,v):assert self.p['revision']==v;self.p['revision']=v+1
    def audit(self,*args):
        if self.fail:raise BusinessRuleError('Audit failed')
        self.logs.append(args)
class EvidenceTests(unittest.TestCase):
    def setUp(self):self.r=Repo()
    def submit(self,user=S,**kw):return submit(user,5,2,1,dict({'expected_revision':int(self.r.p['revision']),'confirm':True,'body':'Results\nTable 1'},**kw),self.r)
    def review(self,user=I,**kw):return review(user,5,2,1,dict({'expected_revision':int(self.r.p['revision']),'confirm':True,'version_no':1,'status':'REVISION_REQUIRED','feedback':'Add evidence'},**kw),self.r)
    def test_version_history(self):
        self.submit();self.review();self.submit(body='Revised results');d=versions(S,5,2,1,self.r);self.assertEqual([r['status'] for r in d['items']],['REVISION_REQUIRED','SUBMITTED']);self.assertEqual(d['items'][0]['body'],'Results\nTable 1');self.assertEqual(d['project_revision'],4);self.assertEqual(len(self.r.logs),3)
    def test_acknowledge_not_milestone_acceptance(self):
        self.submit();self.review(status='ACKNOWLEDGED');self.assertEqual(self.r.ms[0]['status'],'PENDING')
        with self.assertRaises(BusinessRuleError):self.submit()
    def test_foreign(self):
        with self.assertRaises(NotFoundError):self.submit(U(role='STUDENT',student_id=6,user_id=11,is_authenticated=True))
        with self.assertRaises(NotFoundError):versions(U(role='INSTRUCTOR',instructor_id=8,is_authenticated=True),5,2,1,self.r)
    def test_staff_cannot_submit(self):
        with self.assertRaises(PermissionDeniedError):self.submit(I)
    def test_student_cannot_review(self):
        self.submit()
        with self.assertRaises(PermissionDeniedError):self.review(S)
    def test_stale(self):
        with self.assertRaises(BusinessRuleError):self.submit(expected_revision=0)
    def test_closed(self):
        self.r.p['status']='COMPLETED'
        with self.assertRaises(BusinessRuleError):self.submit()
    def test_accepted(self):
        self.r.ms[0]['status']='ACCEPTED'
        with self.assertRaises(BusinessRuleError):self.submit()
    def test_unknown_milestone(self):
        with self.assertRaises(NotFoundError):versions(S,5,2,2,self.r)
    def test_pending_blocks_retry(self):
        self.submit()
        with self.assertRaises(BusinessRuleError):self.submit()
    def test_stale_review(self):
        self.submit()
        with self.assertRaises(BusinessRuleError):self.review(expected_revision=1)
    def test_only_latest(self):
        self.submit();self.review();self.submit()
        with self.assertRaises(BusinessRuleError):self.review()
    def test_bytes_and_validation(self):
        for fields in ({'body':'é'*1501},{'body':'\x00bad'},{'body':' '},{'confirm':1},{'extra':1}):
            with self.assertRaises(ValidationError):self.submit(**fields)
    def test_rollback_submission(self):
        self.r.fail=True
        with self.assertRaises(BusinessRuleError):self.submit()
        self.assertEqual(self.r.rows,[]);self.assertEqual(self.r.p['revision'],1)
    def test_rollback_review(self):
        self.submit();self.r.fail=True
        with self.assertRaises(BusinessRuleError):self.review()
        self.assertEqual(self.r.rows[0]['status'],'SUBMITTED');self.assertEqual(self.r.p['revision'],2)
    def test_reassigned(self):
        self.submit();self.r.p['supervisor_id']=8
        with self.assertRaises(NotFoundError):self.review()
        self.review(A)
    def test_malformed_history(self):
        self.submit();self.r.rows[0]['version_no']=2
        with self.assertRaises(BusinessRuleError):self.review(version_no=2)
