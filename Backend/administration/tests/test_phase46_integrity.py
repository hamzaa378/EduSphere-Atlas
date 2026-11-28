import unittest, copy
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from academic_suite.phase46_integrity import summarize,report,record_review
from core.exceptions import BusinessRuleError,ValidationError,PermissionDeniedError,NotFoundError
ADMIN=SimpleNamespace(role='ADMIN',is_authenticated=True,user_id=1)
STUDENT=SimpleNamespace(role='STUDENT',is_authenticated=True,user_id=2)
BASE=dict(student_id=5,course_id=9,semester_id=2,enrollment_status='ENROLLED',offering_status='OPEN',course_code='HIST101',marks=2,grades=0,attendance=0,submissions=0,quiz_attempts=2)
ROWS=[dict(BASE,enrollment_id=44,offering_id=21,section_code='G'),dict(BASE,enrollment_id=108,offering_id=62,section_code='D',marks=1,quiz_attempts=1)]
class Repo:
    def __init__(self):self.data=copy.deepcopy(ROWS);self.events=[];self.locked=False;self.fail=False;self.called=0
    @contextmanager
    def transaction(self):
        before=self.events[:]
        try:yield
        except Exception:self.events=before;raise
    def lock_student(self,s):self.locked=True
    def rows(self,term,sid=None,cid=None):
        self.called+=1;return [r for r in self.data if r['semester_id']==term and (sid is None or (r['student_id'],r['course_id'])==(sid,cid))]
    def audit(self,*a):
        self.events.append(a)
        if self.fail:raise BusinessRuleError('audit failed')
class Reviews(unittest.TestCase):
    def setUp(self):
        self.r=Repo();self.g=report(ADMIN,2,self.r)['groups'][0];self.p=dict(student_id=5,course_id=9,preferred_enrollment_id=44,snapshot_sha256=self.g['snapshot_sha256'],reason='Review required, preserve attempts',confirm=True)
    def test_counts(self):self.assertEqual([r['marks'] for r in self.g['members']],[2,1]);self.assertTrue(self.g['historical_activity_present'])
    def test_stable_sort(self):self.assertEqual(summarize(ROWS[::-1],2),summarize(ROWS,2))
    def test_empty(self):self.assertEqual(summarize([],2),[])
    def test_incomplete(self):
        with self.assertRaises(BusinessRuleError):summarize(ROWS[:1],2)
    def test_duplicate_row(self):
        with self.assertRaises(BusinessRuleError):summarize(ROWS+[ROWS[0]],2)
    def test_wrong_term(self):
        with self.assertRaises(BusinessRuleError):summarize(ROWS,3)
    def test_negative(self):
        with self.assertRaises(BusinessRuleError):summarize([dict(ROWS[0],marks=-1),ROWS[1]],2)
    def test_limit(self):
        with self.assertRaises(BusinessRuleError):summarize(ROWS*251,2)
    def test_privacy(self):
        result=summarize([dict(x,student_name='private',answer='secret') for x in ROWS],2)
        self.assertNotIn('private',str(result));self.assertNotIn('secret',str(result))
    def test_read_denied(self):
        n=self.r.called
        with self.assertRaises(PermissionDeniedError):report(STUDENT,2,self.r)
        self.assertEqual(n,self.r.called)
    def test_write_denied(self):
        with self.assertRaises(PermissionDeniedError):record_review(STUDENT,2,self.p,self.r)
        self.assertFalse(self.r.locked)
    def test_confirm(self):
        with self.assertRaises(ValidationError):record_review(ADMIN,2,dict(self.p,confirm=False),self.r)
    def test_fields(self):
        with self.assertRaises(ValidationError):record_review(ADMIN,2,dict(self.p,delete=True),self.r)
    def test_reason(self):
        with self.assertRaises(ValidationError):record_review(ADMIN,2,dict(self.p,reason=' '),self.r)
    def test_invalid_digest(self):
        with self.assertRaises(ValidationError):record_review(ADMIN,2,dict(self.p,snapshot_sha256='x'),self.r)
    def test_stale(self):
        self.r.data[0]['quiz_attempts']+=1
        with self.assertRaises(BusinessRuleError):record_review(ADMIN,2,self.p,self.r)
        self.assertEqual(self.r.events,[])
    def test_foreign_choice(self):
        with self.assertRaises(ValidationError):record_review(ADMIN,2,dict(self.p,preferred_enrollment_id=999),self.r)
    def test_gone(self):
        self.r.data=[]
        with self.assertRaises(NotFoundError):record_review(ADMIN,2,self.p,self.r)
    def test_audit_only(self):
        result=record_review(ADMIN,2,self.p,self.r);self.assertFalse(result['enrollment_changed']);self.assertEqual(self.r.data,ROWS);self.assertTrue(self.r.locked);self.assertEqual(len(self.r.events),1)
    def test_rollback(self):
        self.r.fail=True
        with self.assertRaises(BusinessRuleError):record_review(ADMIN,2,self.p,self.r)
        self.assertEqual(self.r.events,[]);self.assertEqual(self.r.data,ROWS)
class Contracts(unittest.TestCase):
    root=Path(__file__).resolve().parents[3]
    def test_mandatory_app_policy(self):
        s=(self.root/'Backend/academics/registration_repository.py').read_text();self.assertIn('"prevent_duplicate": True',s);self.assertNotIn('and not enabled():return',s)
    def test_batch_policy(self):
        s=(self.root/'Backend/administration/registration_batch.py').read_text();self.assertIn('configured_policy(target,sid)',s);self.assertNotIn('and not enabled()',s)
    def test_routes(self):self.assertIn('DuplicateReview.as_view()', (self.root/'Backend/academic_suite/urls.py').read_text())
class RuntimeContracts(unittest.TestCase):
    root=Path(__file__).resolve().parents[3]
    def function(self,path,name,env):
        import ast
        p=self.root/path;node=next(x for x in ast.walk(ast.parse(p.read_text())) if isinstance(x,ast.FunctionDef) and x.name==name)
        exec(compile(ast.Module(body=[node],type_ignores=[]),str(p),'exec'),env);return env[name]
    def test_default_duplicate_enforcement(self):
        import sys
        from unittest.mock import patch,Mock
        settings=SimpleNamespace(EDU40_REGISTRATION_POLICIES={})
        for raw in (None,{}, {'prevent_duplicate':False,'credit_limit':'12'}):
            with patch.dict(sys.modules,{'django.conf':SimpleNamespace(settings=settings),'academics.registration_extension_repository':SimpleNamespace(db_policy=lambda *a:raw),'academic_suite.phase47_repository':SimpleNamespace(registration_held=lambda *a:False)}):
                f=self.function('Backend/academics/registration_repository.py','configured_policy',{'policy_for':lambda *a:{},'__name__':'academics.registration_repository','__package__':'academics'})
                self.assertTrue(f({'semester_id':2},5)['prevent_duplicate'])
                if raw and 'credit_limit' in raw:self.assertEqual(f({'semester_id':2},5)['credit_limit'],'12')
    def test_research_inventory_scoping(self):
        from unittest.mock import Mock
        from academics.registration_eligibility import ident
        fetch=Mock(return_value=[])
        f=self.function('Backend/academic_suite/phase45_repository.py','projects',{'fetch_all':fetch,'t':lambda x:x,'ident':ident,'BusinessRuleError':BusinessRuleError})
        for role,scope in [('STUDENT','p.STUDENT_ID=?'),('INSTRUCTOR','p.SUPERVISOR_ID=?')]:
            f(None,SimpleNamespace(role=role,is_authenticated=True,student_id=5,instructor_id=5),None)
            self.assertIn(scope,fetch.call_args.args[0]);self.assertEqual(fetch.call_args.args[1],(5,))
        with self.assertRaises(BusinessRuleError):f(None,SimpleNamespace(role='ADMIN',is_authenticated=False),None)
    def test_review_reason_byte_bound(self):
        r=Repo();g=report(ADMIN,2,r)['groups'][0]
        with self.assertRaises(ValidationError):record_review(ADMIN,2,dict(student_id=5,course_id=9,preferred_enrollment_id=44,snapshot_sha256=g['snapshot_sha256'],reason='😀'*240,confirm=True),r)
if __name__=='__main__':unittest.main()
