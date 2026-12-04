"""Portable practice queue transactions, session boundary and candidate fixtures."""
from security_tests.test_rc2c_security import APIRequestFactory, force_authenticate, LMSPrincipal
from django.test import override_settings
from unittest import TestCase
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
from tempfile import TemporaryDirectory
from pathlib import Path
from uuid import uuid4
import json, shutil, subprocess, sqlite3
from quiz import lab_queue as q, rc3c_views as views, rc3c_function_candidate as js
from quiz import coding_judge as judge
from quiz.project_bundle import MARKER
from quiz.rc3c_source_validation import strict_unpack as unpack
from quiz.structured_assessment import canonical
from quiz.config_readiness import describe
from core.exceptions import ValidationError, BusinessRuleError, NotFoundError

STUDENT=LMSPrincipal(17,'student','student@example.invalid','STUDENT','ACTIVE',student_id=2)
ADMIN=LMSPrincipal(18,'administrator','admin@example.invalid','ADMIN','ACTIVE')
RESULT={'status':'success','stdout':'4\n','stderr':'','exit_code':0}

def data(**kw):return {'request_id':str(uuid4()),'language':'python','code':'print(4)','input':'',**kw}


class QueueTests(TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=str(Path(self.tmp.name)/'queue.sqlite3')
        flags=override_settings(RC3C_LAB_QUEUE_ENABLED=True,RC3C_LAB_QUEUE_PATH=self.path,QUIZ_JUDGE_REDIS_URL='')
        flags.enable();self.addCleanup(flags.disable)
        self.sid=str(uuid4())
    def submit(self,payload=None,uid=17,sid=None):return q.submit(uid,sid or self.sid,'STUDENT',payload or data())
    def detail(self,jid):return q.detail(17,self.sid,'STUDENT',jid)
    def test_disabled_never_creates_file(self):
        with override_settings(RC3C_LAB_QUEUE_ENABLED=False),self.assertRaises(BusinessRuleError):self.submit()
        self.assertFalse(Path(self.path).exists())
    def test_relative_or_source_path_refused(self):
        for path in ('queue.sqlite3',str(Path(q.__file__).resolve().parent/'queue.sqlite3')):
            with override_settings(RC3C_LAB_QUEUE_PATH=path),self.assertRaises(BusinessRuleError):self.submit()
    def test_enqueue_and_repeat_same_id(self):
        payload=data();one=self.submit(payload);two=self.submit(payload);self.assertEqual(one,two);self.assertEqual(len(q.listing(17,self.sid,'STUDENT')),1);self.assertNotIn('payload',one)
    def test_changed_snapshot_conflict(self):
        payload=data();self.submit(payload)
        with self.assertRaises(BusinessRuleError):self.submit({**payload,'code':'print(5)'})
    def test_strict_fields_and_types(self):
        for payload in (data(image='x'),data(language=[]),data(code=3),data(input='é'*2049),data(request_id='invalid'),data(code='x'*40001)):
            with self.subTest(payload=str(payload)[:70]),self.assertRaises(ValidationError):self.submit(payload)
    def test_session_and_account_scope(self):
        job=self.submit();self.assertEqual(q.listing(17,str(uuid4()),'STUDENT'),[])
        for uid,sid,role in ((99,self.sid,'STUDENT'),(17,str(uuid4()),'STUDENT'),(17,self.sid,'INSTRUCTOR')):
            with self.assertRaises(NotFoundError):q.detail(uid,sid,role,job['id'],cancel=True)
        self.assertEqual(self.detail(job['id'])['state'],'QUEUED')
    def test_cancel_removes_source(self):
        job=self.submit();self.assertEqual(q.detail(17,self.sid,'STUDENT',job['id'],cancel=True)['state'],'CANCELLED');self.assertEqual(q.detail(17,self.sid,'STUDENT',job['id'],cancel=True)['state'],'CANCELLED');self.assertIsNone(q.claim())
        with q.connection() as db:self.assertIsNone(db.execute('SELECT payload FROM lab_job').fetchone()[0])
    def test_claim_erases_source_and_cannot_cancel_running(self):
        job=self.submit();claim=q.claim();self.assertEqual(claim['id'],job['id']);self.assertEqual(json.loads(claim['payload'])['code'],'print(4)')
        with q.connection() as db:self.assertIsNone(db.execute('SELECT payload FROM lab_job').fetchone()[0])
        with self.assertRaises(BusinessRuleError):q.detail(17,self.sid,'STUDENT',job['id'],cancel=True)
    def test_atomic_parallel_idempotency(self):
        payload=data()
        with ThreadPoolExecutor(max_workers=6) as pool:ids=list(pool.map(lambda _:self.submit(payload)['id'],range(12)))
        self.assertEqual(len(set(ids)),1)
    def test_atomic_parallel_account_capacity(self):
        def try_submit(_):
            try:self.submit(sid=str(uuid4()));return True
            except BusinessRuleError:return False
        with ThreadPoolExecutor(max_workers=8) as pool:results=list(pool.map(try_submit,range(12)))
        self.assertEqual(sum(results),q.MAX_ACTIVE_ACCOUNT)
    def test_atomic_parallel_claim_capacity(self):
        for uid in range(20,25):self.submit(uid=uid)
        with ThreadPoolExecutor(max_workers=6) as pool:claimed=[j for j in pool.map(lambda _:q.claim(),range(8)) if j]
        self.assertEqual(len(claimed),q.MAX_RUNNING);self.assertEqual(len({j['id'] for j in claimed}),q.MAX_RUNNING)
    def test_global_capacity(self):
        with patch.object(q,'MAX_RECORDS',2):
            self.submit(uid=18);self.submit(uid=19)
            with self.assertRaises(BusinessRuleError):self.submit(uid=20)
    def test_account_history_capacity_across_sessions(self):
        with patch.object(q,'MAX_ACCOUNT_RECORDS',2):
            for _ in range(2):
                job=self.submit();q.detail(17,self.sid,'STUDENT',job['id'],cancel=True)
            with self.assertRaises(BusinessRuleError):self.submit(sid=str(uuid4()))
    def test_expired_claim_before_dispatch(self):
        job=self.submit()
        def expire(_):
            with q.connection() as db:db.execute('UPDATE lab_job SET expires=0')
            return True
        with patch.object(q,'authorized',side_effect=expire),patch.object(q,'run_custom_code') as run:
            self.assertTrue(q.work_one());run.assert_not_called()
        self.assertEqual(self.detail(job['id'])['reason'],'execution_uncertain')
    def test_corrupt_claim_payload_never_dispatched(self):
        job=self.submit()
        with q.connection() as db:db.execute('UPDATE lab_job SET payload=?',(json.dumps({'language':'python','code':'print(99)','input':''}),))
        with patch.object(q,'authorized',return_value=True),patch.object(q,'run_custom_code') as run:
            self.assertTrue(q.work_one());run.assert_not_called()
        self.assertEqual(self.detail(job['id'])['state'],'FAILED')
    def test_finish_fenced_and_terminal(self):
        job=self.submit();claim=q.claim();self.assertFalse(q.finish({**claim,'lease':str(uuid4())},q.safe_result(RESULT)));self.assertTrue(q.finish(claim,q.safe_result(RESULT)));self.assertFalse(q.finish(claim,None,'judge_unavailable'));self.assertEqual(self.detail(job['id'])['result'],RESULT)
    def test_expired_lease_never_replayed(self):
        job=self.submit();claim=q.claim()
        with q.connection() as db:db.execute('UPDATE lab_job SET expires=0')
        self.assertFalse(q.finish(claim,q.safe_result(RESULT)));self.assertIsNone(q.claim());self.assertEqual(self.detail(job['id'])['reason'],'execution_uncertain')
    def test_queued_expiry_and_retention(self):
        job=self.submit()
        with q.connection() as db:db.execute('UPDATE lab_job SET created=0')
        self.assertIsNone(q.claim());self.assertEqual(self.detail(job['id'])['state'],'EXPIRED')
        with q.connection() as db:db.execute('UPDATE lab_job SET updated=0')
        self.assertEqual(q.listing(17,self.sid,'STUDENT'),[])
    def test_worker_auth_failure_no_dispatch(self):
        job=self.submit()
        with patch.object(q,'authorized',return_value=False),patch.object(q,'run_custom_code') as run:self.assertTrue(q.work_one());run.assert_not_called()
        self.assertEqual(self.detail(job['id'])['reason'],'authorization_expired')
    def test_worker_rechecks_after_dispatch(self):
        job=self.submit()
        with patch.object(q,'authorized',side_effect=[True,False]),patch.object(q,'run_custom_code',return_value=RESULT) as run:self.assertTrue(q.work_one());run.assert_called_once_with('python','print(4)','',runtime_profile='standard')
        self.assertIsNone(self.detail(job['id'])['result']);self.assertEqual(self.detail(job['id'])['reason'],'authorization_expired')
    def test_worker_safe_result_and_no_automatic_replay(self):
        job=self.submit()
        with patch.object(q,'authorized',return_value=True),patch.object(q,'run_custom_code',return_value={**RESULT,'extra':'private'}):self.assertTrue(q.work_one());self.assertFalse(q.work_one())
        self.assertEqual(self.detail(job['id'])['result'],RESULT)
    def test_worker_infrastructure_failure_no_exception_text(self):
        job=self.submit()
        with patch.object(q,'authorized',return_value=True),patch.object(q,'run_custom_code',side_effect=RuntimeError('SECRET PATH')):self.assertTrue(q.work_one())
        self.assertEqual(self.detail(job['id'])['state'],'FAILED');self.assertNotIn('SECRET',str(self.detail(job['id'])))
    def test_result_bounds(self):
        for report in ({**RESULT,'exit_code':True},{**RESULT,'stdout':'x'*131073},{**RESULT,'stderr':'x'*16385},{**RESULT,'status':'arbitrary'}):
            with self.assertRaises(ValueError):q.safe_result(report)
    def test_actual_views_student_and_no_store(self):
        factory=APIRequestFactory();req=factory.post('/',data(),format='json');force_authenticate(req,user=STUDENT,token={'sid':self.sid})
        res=views.LabQueueView.as_view()(req);self.assertEqual(res.status_code,202);self.assertIn('no-store',res['Cache-Control']);jid=res.data['data']['id']
        req=factory.get('/');force_authenticate(req,user=STUDENT,token={'sid':str(uuid4())});res=views.LabJobView.as_view()(req,job_id=jid);self.assertEqual(res.status_code,404)
    def test_actual_view_admin_denied(self):
        req=APIRequestFactory().post('/',data(),format='json');force_authenticate(req,user=ADMIN,token={'sid':self.sid})
        with patch.object(q,'submit') as submit:self.assertEqual(views.LabQueueView.as_view()(req).status_code,403);submit.assert_not_called()
    def test_disabled_capability_view(self):
        req=APIRequestFactory().get('/');force_authenticate(req,user=STUDENT,token={'sid':self.sid})
        with override_settings(RC3C_LAB_QUEUE_ENABLED=False):self.assertEqual(views.LabQueueView.as_view()(req).data['data'],{'enabled':False,'items':[]})
    def test_worker_account_identity_and_session(self):
        job=self.submit();claim=q.claim()
        with patch('accounts.repository.get_user_by_id',return_value={'user_id':17,'role':'STUDENT','account_status':'ACTIVE'}),patch('accounts.repository.get_student_id_by_user_id',return_value=2),patch('accounts.auth_sessions.session_is_active',return_value=True) as session,patch('database.connection.close_thread_connection') as close:
            self.assertTrue(q.authorized(claim));session.assert_called_once_with(17,self.sid);close.assert_called_once()
    def test_worker_revoked_role_never_checks_session(self):
        job=self.submit();claim=q.claim()
        with patch('accounts.repository.get_user_by_id',return_value={'user_id':17,'role':'INSTRUCTOR','account_status':'ACTIVE'}),patch('accounts.auth_sessions.session_is_active') as session,patch('database.connection.close_thread_connection'):
            self.assertFalse(q.authorized(claim));session.assert_not_called()


class HardeningTests(TestCase):
    def test_project_rejects_duplicate_keys(self):
        for raw in ('{"main":"a","main":"b","files":{}}','{"main":"a","files":{"x.py":"a","x.py":"b"}}'):
            with self.assertRaises(ValueError):unpack('python',MARKER+raw)
    def test_project_rejects_excessive_nesting(self):
        with self.assertRaises(ValueError):unpack('python',MARKER+'['*3000+']'*3000)
    def test_invalid_unicode_keys_rejected(self):
        with self.assertRaises(UnicodeError):canonical({'\ud800':1})
    def test_duplicate_stored_answer_no_execution(self):
        config=json.dumps({'languages':['python'],'tests':[{'input':'','expected_output':'1'}]})
        with patch.object(judge,'_run_sandbox') as runner:
            score,correct,note=judge.evaluate_code(config,'{"language":"python","code":"a","code":"b"}',10);self.assertEqual(score,0);self.assertFalse(correct);runner.assert_not_called()
    def test_readiness_weight_diagnostics(self):
        report=describe(judge.validate_config({'languages':['python'],'tests':[{'input':'x','expected_output':'a','hidden':False,'weight':1},{'input':'x','expected_output':'b','weight':9}]}));self.assertEqual(report['distinct_input_count'],1);self.assertEqual(report['hidden_weight'],9);self.assertEqual(report['public_weight'],1);self.assertTrue(report['dominant_case']);self.assertEqual(report['conflicting_exact_case_groups'],[[1,2]])
    def test_js_candidate_not_official_mode(self):
        with self.assertRaises(judge.CodingConfigurationError):judge.validate_config({'languages':['javascript'],'assessment_mode':'javascript_function','function_signature':{'name':'solve','parameters':['x']},'tests':[{'input':'[1]','expected_output':'1'}]})
    def test_js_candidate_payload_contains_no_expected_value(self):
        payload=js.prepare('solve',['a','b'],'module.exports={solve:(a,b)=>a+b};','[2,3]');self.assertEqual(set(payload),{'language','code','input'});self.assertEqual(unpack('javascript',payload['code'])['files']['student_solution.js'],'module.exports={solve:(a,b)=>a+b};')
    def test_js_candidate_argument_validation(self):
        for name,params,stdin in (('constructor',['a'],'[1]'),('solve',['a','a'],'[1,2]'),('solve',['a'],'[]'),('solve',['a'],'[{"x":1,"x":2}]'),('solve',['a'],'[NaN]')):
            with self.assertRaises(ValueError):js.prepare(name,params,'module.exports={};',stdin)
    def test_js_candidate_result_validation(self):
        self.assertEqual(js.parse_result({**RESULT,'stdout':'{"z":2,"a":1}\n'}),'{"a":1,"z":2}')
        for raw in ('{"a":1,"a":2}','NaN','"'+'x'*8192+'"','{"\\ud800":1}'):
            with self.assertRaises(ValueError):js.parse_result({**RESULT,'stdout':raw})
