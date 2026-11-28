import unittest
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from administration.registration_window import read, update, validate_window, MAX_REVISION
from administration.bulk_enrollment import plan, process
from administration.tests.test_phase38_institutional import FakeRepo, ADMIN, STUDENT, PAYLOAD, SECRET
from core.exceptions import ValidationError, PermissionDeniedError, NotFoundError, BusinessRuleError

OPEN='2026-12-01T00:00:00Z'
CLOSE='2027-01-01T00:00:00Z'
PAY={'opens_utc':OPEN,'closes_utc':CLOSE,'expected_revision':0,'confirm':True}

class PolicyRepo:
    def __init__(self):
        self.row=dict(opens_utc=None,closes_utc=None,revision=0,window_status='UNRESTRICTED')
        self.calls=[];self.audit_failure=False
    def snapshot(self,sid,*,lock):
        self.calls.append(('snapshot',sid,lock));return self.row.copy() if self.row else None
    @contextmanager
    def transaction(self):
        saved=self.row.copy() if self.row else None
        self.calls.append(('begin',))
        try:yield
        except Exception:
            self.row=saved;self.calls.append(('rollback',));raise
        else:self.calls.append(('commit',))
    def update(self,sid,opens,closes,expected):
        self.calls.append(('update',sid,expected));self.row=dict(opens_utc=opens,closes_utc=closes,revision=expected+1,window_status='UNRESTRICTED' if opens is None else 'BEFORE_OPEN')
    def audit(self,actor,sid,old,opens,closes):
        self.calls.append(('audit',actor,sid))
        if self.audit_failure:raise RuntimeError('audit failure')

class WindowPolicyTests(unittest.TestCase):
    def setUp(self):self.repo=PolicyRepo()
    def test_valid_window(self):self.assertEqual(validate_window(OPEN,CLOSE),(OPEN,CLOSE))
    def test_disabled_window(self):self.assertEqual(validate_window(None,None),(None,None))
    def test_invalid_timestamp(self):
        for invalid in ('2026-02-30T00:00:00Z','2026-12-01T00:00:00+05:30','2026-12-01','2026-12-01T00:00:00.1Z','1999-01-01T00:00:00Z',True,1,'2026-12-01T24:00:00Z','2026-12-01T00:00:60Z'):
            with self.subTest(invalid=invalid),self.assertRaises(ValidationError):validate_window(invalid,CLOSE)
    def test_invalid_pairs(self):
        for a,b in ((None,CLOSE),(OPEN,None),(CLOSE,OPEN),(OPEN,OPEN)):
            with self.subTest(a=a,b=b),self.assertRaises(ValidationError):validate_window(a,b)
    def test_default_read_only(self):
        r=read(ADMIN,3,self.repo);self.assertEqual(r['window_status'],'UNRESTRICTED');self.assertEqual(self.repo.calls,[('snapshot',3,False)])
    def test_student_denied(self):
        for fn,args in ((read,(STUDENT,3,self.repo)),(update,(STUDENT,3,PAY,self.repo))):
            with self.assertRaises(PermissionDeniedError):fn(*args)
        self.assertEqual(self.repo.calls,[])
    def test_unauthenticated_admin_denied(self):
        with self.assertRaises(PermissionDeniedError):read(SimpleNamespace(role='ADMIN',user_id=1,is_authenticated=False),3,self.repo)
        self.assertEqual(self.repo.calls,[])
    def test_missing_semester(self):
        self.repo.row=None
        with self.assertRaises(NotFoundError):read(ADMIN,3,self.repo)
    def test_bad_id(self):
        with self.assertRaises(ValidationError):read(ADMIN,True,self.repo)
    def test_write_atomic_and_audited(self):
        r=update(ADMIN,3,PAY,self.repo);self.assertTrue(r['changed']);self.assertEqual(r['revision'],1)
        self.assertEqual(self.repo.calls,[('begin',),('snapshot',3,True),('update',3,0),('audit',17,3),('snapshot',3,False),('commit',)])
    def test_stale_revision(self):
        self.repo.row['revision']=1
        with self.assertRaises(BusinessRuleError):update(ADMIN,3,PAY,self.repo)
        self.assertEqual(self.repo.calls[-1],('rollback',));self.assertNotIn(('update',3,0),self.repo.calls)
    def test_audit_failure_rollback(self):
        self.repo.audit_failure=True
        with self.assertRaises(RuntimeError):update(ADMIN,3,PAY,self.repo)
        self.assertEqual(self.repo.row['revision'],0);self.assertIsNone(self.repo.row['opens_utc'])
    def test_noop_no_revision_change(self):
        r=update(ADMIN,3,{**PAY,'opens_utc':None,'closes_utc':None},self.repo);self.assertFalse(r['changed']);self.assertEqual(r['revision'],0);self.assertNotIn(('update',3,0),self.repo.calls)
    def test_disable_requires_matching_revision(self):
        update(ADMIN,3,PAY,self.repo)
        r=update(ADMIN,3,{**PAY,'opens_utc':None,'closes_utc':None,'expected_revision':1},self.repo);self.assertEqual(r['window_status'],'UNRESTRICTED');self.assertEqual(r['revision'],2)
    def test_no_extra_fields_or_implicit_confirm(self):
        for p in ({**PAY,'force':True},{**PAY,'confirm':1},{**PAY,'expected_revision':True},{**PAY,'expected_revision':-1},{**PAY,'expected_revision':MAX_REVISION+1}):
            with self.subTest(p=p),self.assertRaises(ValidationError):update(ADMIN,3,p,self.repo)
        self.assertEqual(self.repo.calls,[])
    def test_revision_limit(self):
        self.repo.row['revision']=MAX_REVISION
        with self.assertRaises(BusinessRuleError):update(ADMIN,3,{**PAY,'expected_revision':MAX_REVISION},self.repo)
    def test_invalid_state_fails_closed(self):
        self.repo.row['window_status']='OPEN'
        with self.assertRaises(BusinessRuleError):read(ADMIN,3,self.repo)

class EnrollmentWindowTests(unittest.TestCase):
    def setUp(self):self.repo=FakeRepo()
    def test_unrestricted_and_open(self):
        for state in ('UNRESTRICTED','OPEN'):
            self.repo.off['window_status']=state
            self.assertTrue(process(ADMIN,PAYLOAD,self.repo,SECRET,now=1000)['can_commit'])
    def test_before_open_and_closed(self):
        for state in ('BEFORE_OPEN','CLOSED'):
            self.repo.off['window_status']=state
            result=process(ADMIN,PAYLOAD,self.repo,SECRET,now=1000)
            self.assertIn('REGISTRATION_WINDOW_CLOSED',result['blockers']);self.assertIsNone(result['preview_token'])
    def test_policy_change_stales_preview(self):
        p=process(ADMIN,PAYLOAD,self.repo,SECRET,now=1000);self.repo.off['registration_revision']=1
        with self.assertRaises(BusinessRuleError):process(ADMIN,{**PAYLOAD,'confirm':True,'preview_token':p['preview_token']},self.repo,SECRET,now=1001,commit=True)
        self.assertEqual(self.repo.writes,[])
    def test_close_between_preview_and_commit(self):
        p=process(ADMIN,PAYLOAD,self.repo,SECRET,now=1000);self.repo.off['window_status']='CLOSED'
        with self.assertRaises(BusinessRuleError):process(ADMIN,{**PAYLOAD,'confirm':True,'preview_token':p['preview_token']},self.repo,SECRET,now=1001,commit=True)
        self.assertEqual(self.repo.writes,[])
    def test_unknown_state_fails_closed(self):
        self.repo.off.pop('window_status')
        with self.assertRaises(BusinessRuleError):process(ADMIN,PAYLOAD,self.repo,SECRET,now=1000)

class SourceContracts(unittest.TestCase):
    root=Path(__file__).resolve().parents[3]
    def test_admin_route(self):
        root=self.root/'Backend/administration';s=(root/'registration_window_views.py').read_text()
        self.assertIn('permission_classes = [IsAdmin]',s);self.assertIn('LMSJWTAuthentication',s);self.assertIn('no-store, private',s)
        self.assertIn('RegistrationWindowView.as_view()', (root/'urls.py').read_text())
    def test_student_self_enrollment_and_audit_same_transaction(self):
        import ast
        tree=ast.parse((self.root/'Backend/academics/services.py').read_text())
        cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='EnrollmentService')
        method=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='enroll_student')
        transaction=next(n for n in method.body if isinstance(n,ast.With))
        calls={n.func.id for n in ast.walk(transaction) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name)}
        self.assertTrue({'enroll_student','log_activity','oracle_transaction'}<=calls)
    def test_adapter_bound_updates_and_null_clear(self):
        import ast
        from unittest.mock import Mock
        from contextlib import nullcontext
        path=self.root/'Backend/administration/registration_window_repository.py'
        cls=next(n for n in ast.parse(path.read_text()).body if isinstance(n,ast.ClassDef))
        env={'oracle_transaction':nullcontext,'t':lambda x:x,'fetch_one':Mock(),'execute':Mock(return_value=1),'log_activity':Mock(),'BusinessRuleError':BusinessRuleError}
        exec(compile(ast.Module(body=[cls],type_ignores=[]),str(path),'exec'),env)
        repo=env['OracleRegistrationWindow']()
        repo.update(3,OPEN,CLOSE,0)
        sql,params=env['execute'].call_args.args
        self.assertEqual(params,(OPEN,CLOSE,3,0));self.assertIn('REGISTRATION_REVISION=?',sql);self.assertNotIn(OPEN,sql)
        repo.update(3,None,None,1)
        sql,params=env['execute'].call_args.args
        self.assertEqual(params,(3,1));self.assertIn('REGISTRATION_OPENS_UTC=NULL',sql)
        env['execute'].return_value=0
        with self.assertRaises(BusinessRuleError):repo.update(3,None,None,1)

if __name__=='__main__':unittest.main()
