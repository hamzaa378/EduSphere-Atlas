import copy,hashlib,unittest,json
from contextlib import contextmanager
from types import SimpleNamespace as U
from unittest.mock import patch
from academic_suite import phase75_workflows as w,phase75_deadlines as d
from core.exceptions import BusinessRuleError,PermissionDeniedError,NotFoundError,ValidationError
A=U(role='ADMIN',user_id=1,is_authenticated=True)
S=U(role='STUDENT',user_id=2,student_id=2,is_authenticated=True)
S2=U(role='STUDENT',user_id=3,student_id=3,is_authenticated=True)
I=U(role='INSTRUCTOR',user_id=4,instructor_id=4,is_authenticated=True)
WHY='Reviewed student attendance and requirements'
PDF=b'%PDF-1.4\nexample\n%%EOF\n'
class Tx:
    @contextmanager
    def transaction(self):
        old=copy.deepcopy(self.__dict__)
        try:yield
        except Exception:self.__dict__.clear();self.__dict__.update(old);raise
    def audit(self,*args):
        if getattr(self,'fail',False):raise BusinessRuleError('audit failure')
class Case(Tx):
    def __init__(self):self.rows=[];self.status='ENROLLED';self.fail=False
    def enrollment(self,e,lock=False):return dict(offering_id=4.,student_id=2.,enrollment_status=self.status) if e==1 else None
    def case_rows(self,e):return self.rows
    def insert_case(self,e,r,s,n,a):self.rows.append(dict(revision=r,case_state=s,note=n,actor_id=a,created_at='today'))
class Cases(unittest.TestCase):
    def setUp(self):self.r=Case()
    def save(self,state='OPEN',rev=0,who=A,eid=1,**kw):return w.change_case(who,eid,dict(dict(confirm=True,expected_revision=rev,case_state=state,note=WHY),**kw),self.r)
    def test_lifecycle(self):
        self.assertEqual(self.save()['case_state'],'OPEN');self.save('FOLLOW_UP',1);self.save('RESOLVED',2);self.assertEqual(self.save('OPEN',3)['revision'],4)
    def test_denied(self):
        with self.assertRaises(PermissionDeniedError):self.save(who=S)
    def test_invalid(self):
        for s in ('INVALID','RESOLVED'):
            with self.assertRaises((BusinessRuleError,ValidationError)):self.save(s)
    def test_stale(self):
        self.save()
        with self.assertRaises(BusinessRuleError):self.save('RESOLVED',0)
    def test_rollback(self):
        self.r.fail=True
        with self.assertRaises(BusinessRuleError):self.save()
        self.assertEqual(self.r.rows,[])
    def test_no_enrollment(self):
        with self.assertRaises(NotFoundError):self.save(eid=9)
    def test_dropped(self):
        self.r.status='DROPPED'
        with self.assertRaises(BusinessRuleError):self.save()
    def test_confirmation(self):
        with self.assertRaises(ValidationError):self.save(confirm=False)
class Snapshot(Tx):
    def __init__(self):self.rows=[];self.lock='LOCKED';self.fail=False;self.report=dict(program_id=1,semester_id=2,program_revision=3,offerings=[{'status':'CURRENT'}],current_offerings=1,outcomes=[{'suppressed':True,'attainment_percent':None}])
    def serialize(self):pass
    def lock_program(self,p):return p==1
    def program_exists(self,p):return p==1
    def term_exists(self,t):return t==2
    def lock_state(self,u,t):return dict(lock_state=self.lock,revision=4)
    def snapshots(self,p,t):return self.rows
    def snapshot(self,p,t,r):return self.rows[r-1] if p==1 and t==2 and 0<r<=len(self.rows) else None
    def program_rows(self,*a):return []
    def insert_snapshot(self,p,t,r,pr,lr,raw,dig,a,n):self.rows.append(dict(revision=r,program_revision=pr,lock_revision=lr,snapshot_sha256=dig,snapshot_json=raw,reason=n,created_at='today'))
class Snapshots(unittest.TestCase):
    def setUp(self):self.r=Snapshot()
    def save(self,rev=0,user=A):
        with patch.object(w,'program_report',return_value=self.r.report):return w.capture(user,1,2,dict(confirm=True,expected_revision=rev,threshold_percent=60,reason=WHY),self.r)
    def test_snapshot_preserves_old(self):
        first=self.save();self.r.report['program_revision']=4;second=self.save(1);self.assertNotEqual(first['sha256'],second['sha256']);self.assertEqual(w.read_snapshot(A,1,2,1,self.r),first)
    def test_suppression(self):self.assertIsNone(self.save()['snapshot']['report']['outcomes'][0]['attainment_percent'])
    def test_unlocked(self):
        self.r.lock='UNLOCKED'
        with self.assertRaises(BusinessRuleError):self.save()
    def test_incomplete(self):
        self.r.report['current_offerings']=0
        with self.assertRaises(BusinessRuleError):self.save()
    def test_stale(self):
        self.save()
        with self.assertRaises(BusinessRuleError):self.save()
    def test_denied(self):
        with self.assertRaises(PermissionDeniedError):self.save(user=I)
    def test_rollback(self):
        self.r.fail=True
        with self.assertRaises(BusinessRuleError):self.save()
        self.assertEqual(self.r.rows,[])
    def test_corruption(self):
        self.save();self.r.rows[0]['snapshot_json']='{}'
        with self.assertRaises(BusinessRuleError):w.read_snapshot(A,1,2,1,self.r)
class Attach(Tx):
    def __init__(self):self.p=dict(student_id=2,supervisor_id=4,status='ACTIVE',revision=1.);self.m=dict(milestone_no=1.,status='PENDING');self.ev=[dict(version_no=1.,status='SUBMITTED')];self.f=None;self.fail=False
    def project(self,s,t,lock=False):return self.p if s==2 and t==1 else None
    def milestones(self,*a):return [self.m]
    def evidence(self,*a):return self.ev
    def attachment(self,s,t,n,v,body=False):return self.f
    def insert_attachment(self,s,t,n,v,body,digest,a):self.f=dict(size_bytes=len(body),file_sha256=digest,file_data=body,created_at='today')
    def bump(self,*a):self.p['revision']+=1
class Attachments(unittest.TestCase):
    def setUp(self):self.r=Attach()
    def save(self,user=S,ver=1,revision=1,body=PDF):return w.upload_attachment(user,2,1,1,ver,revision,body,self.r)
    def test_upload_download(self):
        self.assertEqual(self.save()['sha256'],hashlib.sha256(PDF).hexdigest());self.assertEqual(w.download_attachment(I,2,1,1,1,self.r),PDF)
    def test_access(self):
        self.save()
        with self.assertRaises(NotFoundError):w.download_attachment(S2,2,1,1,1,self.r)
    def test_supervisor_reassigned(self):
        self.save();self.r.p['supervisor_id']=5
        with self.assertRaises(NotFoundError):w.download_attachment(I,2,1,1,1,self.r)
    def test_staff_upload_denied(self):
        with self.assertRaises(PermissionDeniedError):self.save(I)
    def test_stale(self):
        with self.assertRaises(BusinessRuleError):self.save(revision=2)
    def test_immutable(self):
        self.save()
        with self.assertRaises(BusinessRuleError):self.save(revision=2)
    def test_acknowledged(self):
        self.r.ev[-1]['status']='ACKNOWLEDGED'
        with self.assertRaises(BusinessRuleError):self.save()
    def test_invalid_pdf(self):
        for b in [b'exe',b'%PDF-1.4',b'%PDF-'+b'x'*(w.MAX_PDF)+b'%%EOF']:
            with self.assertRaises(ValidationError):self.save(body=b)
    def test_tamper(self):
        self.save();self.r.f['file_sha256']='0'*64
        with self.assertRaises(BusinessRuleError):w.download_attachment(S,2,1,1,1,self.r)
    def test_rollback(self):
        self.r.fail=True
        with self.assertRaises(BusinessRuleError):self.save()
        self.assertIsNone(self.r.f);self.assertEqual(self.r.p['revision'],1.)
class Extension(Tx):
    def __init__(self):self.prior=dict(revision=1.,due_local='2026-12-12T12:00:00.000000',grant_state='GRANTED',reason=WHY);self.sub=False;self.now='2026-12-01T12:00:00.000000';self.fail=False
    def context(self,a,l=False):return dict(offering_id=1.,due_local='2026-12-10T12:00:00.000000',offering_status='OPEN',term_end='2026-12-31',now_local=self.now)
    def enrolled(self,*a):return True
    def latest(self,*a):return self.prior
    def has_submissions(self,*a):return self.sub
    def insert_revocation(self,a,s,r,due,why,actor):self.prior=dict(revision=r,due_local=due,grant_state='REVOKED',reason=why)
class Revocation(unittest.TestCase):
    def setUp(self):self.r=Extension()
    def revoke(self,rev=1,who=A):return d.revoke(who,1,2,dict(confirm=True,expected_revision=rev,reason=WHY),self.r)
    def test_revoke(self):
        r=self.revoke();self.assertEqual(r['effective_due_local'],r['base_due_local']);self.assertEqual(r['grant_state'],'REVOKED');self.assertEqual(r['revision'],2)
    def test_stale(self):
        with self.assertRaises(BusinessRuleError):self.revoke(2)
    def test_no_retroactive(self):
        self.r.sub=True
        with self.assertRaises(BusinessRuleError):self.revoke()
        self.r.sub=False;self.r.now='2026-12-11T12:00:00.000000'
        with self.assertRaises(BusinessRuleError):self.revoke()
    def test_role(self):
        with self.assertRaises(PermissionDeniedError):self.revoke(who=S)
    def test_rollback(self):
        self.r.fail=True
        with self.assertRaises(BusinessRuleError):self.revoke()
        self.assertEqual(self.r.prior['grant_state'],'GRANTED')
    def test_sql_aggregate(self):
        self.assertEqual(d.grant_aggregate(False),'MAX(DUE_DATE)');self.assertIn("x.GRANT_STATE='GRANTED'",d.grant_aggregate(True,'x.'));self.assertIn('LAST ORDER BY REVISION',d.grant_aggregate(True))
if __name__=='__main__':unittest.main()
