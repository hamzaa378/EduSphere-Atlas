import unittest
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import Mock
from administration.bulk_enrollment import process, MAX_STUDENTS
from administration.term_readiness import term_readiness, project_readiness
from core.exceptions import ValidationError, PermissionDeniedError, BusinessRuleError, NotFoundError

ADMIN=SimpleNamespace(role='ADMIN', user_id=17, is_authenticated=True)
STUDENT=SimpleNamespace(role='STUDENT', user_id=5, is_authenticated=True)
SECRET='test-only-secret'
PAYLOAD={'offering_id':3,'student_ids':[9,8]}

class FakeRepo:
    def __init__(self):
        self.off={'capacity':10,'occupied':2,'offering_status':'OPEN','window_status':'UNRESTRICTED','registration_revision':0}
        self.rows=[dict(student_id=i,student_status='ACTIVE',account_status='ACTIVE',role='STUDENT',enrollment_status=None) for i in (8,9)]
        self.writes=[];self.calls=[];self.fail=False
    def snapshot(self,oid,ids,*,lock):
        self.calls.append(('snapshot',lock))
        return self.off,[r for r in self.rows if r['student_id'] in ids]
    @contextmanager
    def transaction(self):
        self.calls.append(('begin',))
        saved=list(self.writes)
        try: yield
        except Exception:
            self.writes=saved;self.calls.append(('rollback',));raise
        else:self.calls.append(('commit',))
    def enroll(self,sid,oid):
        self.writes.append(('enroll',sid,oid))
    def audit(self,actor,sid,oid):
        if self.fail and sid==9:raise RuntimeError('audit failed')
        self.writes.append(('audit',actor,sid,oid))

class EnrollmentTests(unittest.TestCase):
    def setUp(self): self.repo=FakeRepo()
    def preview(self,**kw):return process(ADMIN,PAYLOAD,self.repo,SECRET,now=1000,**kw)
    def commit(self,preview=None,**changes):
        p={**PAYLOAD,'confirm':True,'preview_token':(preview or self.preview())['preview_token'],**changes}
        return process(ADMIN,p,self.repo,SECRET,commit=True,now=1001)
    def test_preview_read_only(self):
        p=self.preview();self.assertTrue(p['can_commit']);self.assertEqual(self.repo.writes,[]);self.assertEqual(self.repo.calls,[('snapshot',False)])
        self.assertEqual([x['student_id'] for x in p['students']],[8,9])
    def test_commit_transaction_and_audit(self):
        r=self.commit();self.assertEqual(r['enrolled_count'],2);self.assertEqual(self.repo.calls[-3:],[('begin',),('snapshot',True),('commit',)])
        self.assertEqual(len(self.repo.writes),4)
    def test_audit_failure_rolls_back(self):
        self.repo.fail=True
        with self.assertRaises(RuntimeError):self.commit()
        self.assertEqual(self.repo.writes,[]);self.assertEqual(self.repo.calls[-1],('rollback',))
    def test_capacity_change_stales_preview(self):
        p=self.preview();self.repo.off['occupied']=3
        with self.assertRaises(BusinessRuleError):self.commit(p)
        self.assertEqual(self.repo.writes,[])
    def test_capacity_counts_completed_according_to_adapter(self):
        self.repo.off['occupied']=9;self.assertIn('INSUFFICIENT_CAPACITY',self.preview()['blockers'])
    def test_existing_dropped_enrollment_not_recreated(self):
        self.repo.rows[0]['enrollment_status']='DROPPED';self.assertFalse(self.preview()['can_commit'])
    def test_inactive_student(self):
        self.repo.rows[0]['account_status']='LOCKED';self.assertFalse(self.preview()['can_commit'])
    def test_missing_student(self):
        self.repo.rows.pop();self.assertFalse(self.preview()['can_commit'])
    def test_non_open(self):
        self.repo.off['offering_status']='PLANNED';self.assertFalse(self.preview()['can_commit'])
    def test_expired(self):
        p=self.preview()
        with self.assertRaises(ValidationError):process(ADMIN,{**PAYLOAD,'confirm':True,'preview_token':p['preview_token']},self.repo,SECRET,commit=True,now=1601)
    def test_wrong_admin(self):
        p=self.preview();other=SimpleNamespace(role='ADMIN',user_id=18,is_authenticated=True)
        with self.assertRaises(BusinessRuleError):process(other,{**PAYLOAD,'confirm':True,'preview_token':p['preview_token']},self.repo,SECRET,commit=True,now=1001)
    def test_tampered_token(self):
        p=self.preview()
        with self.assertRaises(BusinessRuleError):self.commit(p,preview_token='1000.'+'0'*64)
    def test_non_ascii_token_rejected(self):
        with self.assertRaises(ValidationError):self.commit(preview_token="1000."+"é"*64)
    def test_explicit_confirmation(self):
        with self.assertRaises(ValidationError):self.commit(confirm='true')
    def test_student_denied_before_repository(self):
        with self.assertRaises(PermissionDeniedError):process(STUDENT,PAYLOAD,self.repo,SECRET)
        self.assertEqual(self.repo.calls,[])
    def test_invalid_requests_before_repository(self):
        for ids in ([],[1,1],[True],[1.0],['1'],[0],list(range(1,MAX_STUDENTS+2))):
            with self.subTest(ids=ids), self.assertRaises(ValidationError):process(ADMIN,{**PAYLOAD,'student_ids':ids},self.repo,SECRET)
        self.assertEqual(self.repo.calls,[])
    def test_extra_fields_rejected(self):
        with self.assertRaises(ValidationError):process(ADMIN,{**PAYLOAD,'force':True},self.repo,SECRET)
    def test_missing_offering(self):
        self.repo.off=None
        with self.assertRaises(NotFoundError):self.preview()
    def test_replay_after_success(self):
        p=self.preview();self.commit(p);self.repo.rows[0]['enrollment_status']='ENROLLED'
        with self.assertRaises(BusinessRuleError):self.commit(p)
        self.assertEqual(len(self.repo.writes),4)

ROW=dict(offering_id=1,course_code='CS101',section_code='A',offering_status='OPEN',component_count=2,weight_total='100.00',missing_activity_count=0,instructor_count=1)
class ReadinessTests(unittest.TestCase):
    def test_projection(self):
        result=project_readiness([{**ROW,'student_id':9,'marks':88}]);self.assertEqual(result['flagged_count'],0);self.assertNotIn('marks',result['offerings'][0]);self.assertNotIn('student_id',result['offerings'][0])
    def test_flags(self):
        r=project_readiness([{**ROW,'weight_total':'90.00','missing_activity_count':1,'instructor_count':0}]);self.assertEqual(set(r['offerings'][0]['findings']),{'WEIGHT_NOT_100','MISSING_LINKED_ACTIVITY','NO_INSTRUCTOR'})
    def test_no_components(self):
        r=project_readiness([{**ROW,'component_count':0,'weight_total':0}]);self.assertIn('NO_GRADING_COMPONENTS',r['offerings'][0]['findings'])
    def test_bad_aggregate(self):
        for changes in ({'weight_total':'NaN'},{'missing_activity_count':3},{'instructor_count':-1}):
            with self.assertRaises(BusinessRuleError):project_readiness([{**ROW,**changes}])
    def test_duplicate(self):
        with self.assertRaises(BusinessRuleError):project_readiness([ROW,ROW])
    def test_limit(self):
        with self.assertRaises(BusinessRuleError):project_readiness([ROW]*501)
    def test_access(self):
        repo=Mock(return_value=[ROW]);self.assertEqual(term_readiness(ADMIN,3,repo)['semester_id'],3);repo.assert_called_once_with(3)
        repo.reset_mock()
        with self.assertRaises(PermissionDeniedError):term_readiness(STUDENT,3,repo)
        repo.assert_not_called()

class AdapterContractTests(unittest.TestCase):
    def test_bulk_adapter_queries_bound_values_and_existing_procedures(self):
        import ast
        from pathlib import Path
        from contextlib import nullcontext
        root=Path(__file__).resolve().parents[1]
        source=root/'bulk_enrollment_repository.py'
        tree=ast.parse(source.read_text(encoding='utf8'))
        node=next(x for x in tree.body if isinstance(x,ast.ClassDef))
        env={'oracle_transaction':nullcontext,'t':lambda s:s,'fetch_one':Mock(side_effect=[{'capacity':12,'offering_status':'OPEN'},{'n':3},{'window_status':'OPEN','registration_revision':1}]),'fetch_all':Mock(return_value=[]),'execute_procedure':Mock(),'log_activity':Mock(),'ActivityTypes':SimpleNamespace(ENROLLMENT_CREATED='ENROLLMENT_CREATED')}
        exec(compile(ast.Module(body=[node],type_ignores=[]),str(source),'exec'),env)
        repo=env['OracleEnrollmentBatch']();off,rows=repo.snapshot(4,[5,6],lock=True)
        self.assertEqual(off['occupied'],3);self.assertTrue(env['fetch_one'].call_args_list[0].args[0].endswith('FOR UPDATE'))
        self.assertIn("'ENROLLED','COMPLETED'",env['fetch_one'].call_args_list[1].args[0]);self.assertEqual(env['fetch_all'].call_args.args[1],(4,5,6))
        self.assertIn('IN (?,?)',env['fetch_all'].call_args.args[0]);repo.enroll(5,4);repo.audit(17,5,4)
        env['execute_procedure'].assert_called_once_with('PR_ENROLL_STUDENT',(5,4));env['log_activity'].assert_called_once()
    def test_readiness_adapter_is_semester_bound_and_aggregate_only(self):
        import ast
        from pathlib import Path
        source=Path(__file__).resolve().parents[1]/'term_readiness_repository.py'
        node=next(x for x in ast.parse(source.read_text()).body if isinstance(x,ast.FunctionDef))
        env={'t':lambda s:s,'fetch_one':Mock(return_value={'semester_id':3}),'fetch_all':Mock(return_value=[]),'MAX_OFFERINGS':500,'NotFoundError':NotFoundError}
        exec(compile(ast.Module(body=[node],type_ignores=[]),str(source),'exec'),env)
        env['readiness_rows'](3);sql,params=env['fetch_all'].call_args.args
        self.assertEqual(params,(3,));self.assertIn('FETCH FIRST 501 ROWS ONLY',sql);self.assertNotIn('STUDENT_MARK',sql);self.assertNotIn('STUDENT_ID',sql)
        self.assertIn('WHERE co.SEMESTER_ID=?',sql)
    def test_routes_and_admin_guard(self):
        from pathlib import Path
        root=Path(__file__).resolve().parents[1]
        routes=(root/'urls.py').read_text()
        for name in ('EnrollmentBatchPreviewView','EnrollmentBatchCommitView','AdminTermReadinessView'):self.assertIn(name+'.as_view()',routes)
        for name in ('bulk_enrollment_views.py','term_readiness_views.py'):
            s=(root/name).read_text();self.assertIn('permission_classes = [IsAdmin]',s);self.assertIn('LMSJWTAuthentication',s);self.assertIn('no-store, private',s)
