import copy,unittest
from contextlib import contextmanager
from types import SimpleNamespace
from pathlib import Path
from academic_suite.phase63_supervisor import reassign
from academic_suite.phase45_policy import project_detail
from core.exceptions import BusinessRuleError,PermissionDeniedError,ValidationError,NotFoundError
ADMIN=SimpleNamespace(role='ADMIN',is_authenticated=True,user_id=1)
PAYLOAD={'expected_revision':1,'confirm':True,'supervisor_id':8,'reason':'Supervisor workload transfer'}
class Repo:
    def __init__(self):self.row={'student_id':9,'semester_id':2,'supervisor_id':7,'revision':1,'status':'ACTIVE'};self.ms=[{'milestone_no':1,'status':'ACCEPTED','feedback':'Good'}];self.audits=[];self.fail=False;self.locked=False
    @contextmanager
    def transaction(self):
        before=copy.deepcopy((self.row,self.ms,self.audits));self.locked=False
        try:yield
        except Exception:self.row,self.ms,self.audits=before;raise
    def project(self,s,t,lock=False):self.locked=lock;return self.row if (s,t)==(9,2) else None
    def active_supervisor(self,s):return s==8
    def reassign(self,s,t,sup,rev):
        assert self.locked and self.row['revision']==rev;self.row.update(supervisor_id=sup,revision=rev+1)
    def audit(self,*args):
        if self.fail:raise BusinessRuleError('Audit failed')
        self.audits.append(args)
    def milestones(self,*args):return self.ms
class ReassignmentTests(unittest.TestCase):
    def setUp(self):self.repo=Repo()
    def apply(self,**kw):return reassign(ADMIN,9,2,{**PAYLOAD,**kw},self.repo)
    def test_reassign(self):
        before=copy.deepcopy(self.repo.ms);r=self.apply();self.assertEqual(r['revision'],2);self.assertEqual(r['supervisor_id'],8);self.assertEqual(before,self.repo.ms);self.assertIn('old=7; new=8',self.repo.audits[0][2])
    def test_old_supervisor_denied(self):
        self.apply()
        with self.assertRaises(NotFoundError):project_detail(SimpleNamespace(role='INSTRUCTOR',instructor_id=7,is_authenticated=True),9,2,self.repo)
        self.assertEqual(project_detail(SimpleNamespace(role='INSTRUCTOR',instructor_id=8,is_authenticated=True),9,2,self.repo)['project']['supervisor_id'],8)
    def test_stale(self):
        self.repo.row['revision']=2
        with self.assertRaises(BusinessRuleError):self.apply()
    def test_completed(self):
        self.repo.row['status']='COMPLETED'
        with self.assertRaises(BusinessRuleError):self.apply()
    def test_inactive(self):
        with self.assertRaises(BusinessRuleError):self.apply(supervisor_id=99)
    def test_same(self):
        with self.assertRaises(ValidationError):self.apply(supervisor_id=7)
    def test_invalid(self):
        for fields in ({'confirm':1},{'reason':'short'},{'supervisor_id':True},{'extra':True}):
            with self.assertRaises(ValidationError):self.apply(**fields)
    def test_not_admin(self):
        with self.assertRaises(PermissionDeniedError):reassign(SimpleNamespace(role='INSTRUCTOR',is_authenticated=True),9,2,PAYLOAD,None)
    def test_rollback(self):
        self.repo.fail=True
        with self.assertRaises(BusinessRuleError):self.apply()
        self.assertEqual(self.repo.row['supervisor_id'],7);self.assertEqual(self.repo.row['revision'],1)
    def test_source(self):
        root=Path(__file__).resolve().parents[1];s=(root/'phase45_repository.py').read_text();self.assertIn('SET SUPERVISOR_ID=?,REVISION=REVISION+1',s);self.assertIn("AND REVISION=? AND STATUS='ACTIVE'",s);self.assertIn('FOR UPDATE OF u.ACCOUNT_STATUS',s);self.assertIn('/reassign/',(root/'urls.py').read_text())
