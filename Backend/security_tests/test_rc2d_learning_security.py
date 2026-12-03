"""Actual service contracts and local state persistence; no Oracle connection."""
from security_tests.test_rc2c_security import USER,APIRequestFactory,force_authenticate,override_settings,LMSPrincipal
# Import only helpers, not prior unittest classes.
import unittest,json,contextlib,tempfile,time,sqlite3,re
from pathlib import Path
from unittest.mock import patch,Mock
from concurrent.futures import ThreadPoolExecutor
from core import local_state
from core.exceptions import BusinessRuleError,PermissionDeniedError,ValidationError,NotFoundError
from learning.rc2d_progress import progress_details
from collaboration import rc2d_topics,services as community
from assignments import quarantine,rc2d_reuse
from insights import rc2d_verdicts
from insights.views import PrivateVerdictHistoryView
from assignments.views import AssignmentReusePreviewView
from quiz.verdict_history import evidence_payload
from accounts import auth_sessions,authentication
from accounts.tokens import create_access_token
from uuid import uuid4

STUDENT=LMSPrincipal(21,'learner','learner@example.invalid','STUDENT','ACTIVE',student_id=2)
TEACHER=LMSPrincipal(31,'teacher','teacher@example.invalid','INSTRUCTOR','ACTIVE',instructor_id=3)
ADMIN=LMSPrincipal(17,'admin','admin@example.invalid','ADMIN','ACTIVE')

def evidence(kind='assignment',**kw):
    ids={'assignment_id':7,'student_id':2,'version':1} if kind=='assignment' else {'attempt_id':9,'question_id':3,'grading_id':8}
    ids.update(kw)
    return evidence_payload(kind,ids,'config',[dict(case_number=1,hidden=True,weight=2,outcome='pass',earned_weight=2),dict(case_number=2,hidden=False,weight=3,outcome='wrong_output',earned_weight=0)])

class ProgressTests(unittest.TestCase):
    def test_locked_and_partial_excluded(self):
        row={'modules':[dict(module_id=1,lessons=[dict(lesson_id=1,title='One',completed=True)]),dict(module_id=2,locked=True,lessons=[dict(lesson_id=2,title='Private')]),dict(module_id=3,lessons_truncated=True,lessons=[dict(lesson_id=3,title='Partial')]),dict(module_id=4,lessons=[dict(lesson_id=4,title='Next')])],'lessons_truncated':True}
        result=progress_details(row);self.assertEqual(result['module_counts']['complete'],1);self.assertEqual(result['module_counts']['locked'],1);self.assertFalse(result['complete']);self.assertEqual([x['lesson_id'] for x in result['next_lessons']],[4]);self.assertNotIn('Private',str(result))
    def test_empty_is_not_completed(self):self.assertFalse(progress_details({'modules':[dict(module_id=1,lessons=[])]})['complete'])
    def test_full_complete(self):self.assertTrue(progress_details({'modules':[dict(module_id=1,lessons=[dict(lesson_id=1,completed=True)])]})['complete'])

class LocalStateTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=str(Path(self.tmp.name)/'state.sqlite3');self.settings=override_settings(RC2D_LOCAL_STATE_PATH=self.path);self.settings.enable()
    def tearDown(self):self.settings.disable();self.tmp.cleanup()
    def test_markers_durable_and_scoped(self):
        local_state.save_read(21,10,1,9);local_state.save_read(21,10,1,8)
        self.assertEqual(local_state.read_markers(21,10,[1]),{1:9});self.assertEqual(local_state.read_markers(22,10,[1]),{});self.assertEqual(local_state.read_markers(21,11,[1]),{})
    def test_marker_expiration(self):
        local_state.save_read(21,10,1,9,now=time.time()-181*86400);self.assertEqual(local_state.read_markers(21,10,[1]),{})
    def test_bounded_markers(self):
        with patch.object(local_state,'MAX_MARKERS',1):
            local_state.save_read(21,10,1,9)
            with self.assertRaises(ValueError):local_state.save_read(21,10,2,10)
            local_state.save_read(21,10,1,10)
        self.assertEqual(local_state.read_markers(21,10,[1,2]),{1:10})
    def test_concurrent_daily_counter(self):
        local_state.record_event('auth_rejected')
        with ThreadPoolExecutor(max_workers=4) as pool:list(pool.map(lambda _:local_state.record_event('auth_rejected'),range(20)))
        self.assertEqual(local_state.event_history()[0]['count'],21)
    def test_unknown_event_rejected(self):
        with self.assertRaises(ValueError):local_state.record_event('untrusted payload')
    def test_old_event_pruned(self):
        local_state.record_event('auth_rejected',now=time.time()-91*86400);local_state.record_event('auth_limited');self.assertEqual([r['event'] for r in local_state.event_history()],['auth_limited'])
    def test_read_marker_denies_unassigned(self):
        with patch.object(rc2d_topics,'offering_access',side_effect=PermissionDeniedError),patch.object(rc2d_topics,'fetch_one') as query:
            with self.assertRaises(PermissionDeniedError):rc2d_topics.acknowledge(STUDENT,10,1)
            query.assert_not_called()
    def test_acknowledge_is_server_derived(self):
        with patch.object(rc2d_topics,'offering_access'),patch.object(rc2d_topics,'fetch_one',return_value={'post_id':1,'last_post_id':7}):rc2d_topics.acknowledge(STUDENT,10,1)
        rows=[{'post_id':1}]
        with patch.object(rc2d_topics,'fetch_all',return_value=[{'post_id':1,'last_post_id':8}]):rc2d_topics.annotate(STUDENT,10,rows)
        self.assertEqual(rows[0]['read_status'],'unread')

class VerdictTests(unittest.TestCase):
    def test_decode_strict(self):
        result=rc2d_verdicts.decode_evidence(evidence());self.assertEqual(result['cases'][0]['earned_weight'],2)
        self.assertIsNone(rc2d_verdicts.decode_evidence(evidence().replace('"v":1','"v":1,"v":1')))
        self.assertIsNone(rc2d_verdicts.decode_evidence(evidence().replace('[1,1,2,0]','[1,2,2,0]')))
    def test_student_denied_before_read(self):
        with patch.object(rc2d_verdicts,'_access') as access:
            with self.assertRaises(PermissionDeniedError):rc2d_verdicts.report(STUDENT,10)
            access.assert_not_called()
    def test_instructor_cross_course_denied(self):
        with patch.object(rc2d_verdicts,'_access',side_effect=PermissionDeniedError),patch.object(rc2d_verdicts,'fetch_all') as read:
            with self.assertRaises(PermissionDeniedError):rc2d_verdicts.report(TEACHER,10)
            read.assert_not_called()
    def test_actual_view_denies_student(self):
        request=APIRequestFactory().get('/');force_authenticate(request,user=STUDENT)
        self.assertEqual(PrivateVerdictHistoryView.as_view()(request,offering_id=10).status_code,403)
    def test_page_counts_and_malformed_excluded(self):
        records=[dict(log_id=1,activity_date_time='today',scoped_student_id=2,activity_description=evidence()),dict(log_id=2,activity_date_time='today',scoped_student_id=9,activity_description=evidence())]
        with patch.object(rc2d_verdicts,'_access',return_value=10),patch.object(rc2d_verdicts,'fetch_all',return_value=records) as query: result=rc2d_verdicts.report(TEACHER,10)
        self.assertEqual(result['page_counts']['pass'],1);self.assertEqual(result['invalid_records'],1);self.assertEqual(query.call_args.args[1],(10,10));self.assertNotIn('activity_description',result['items'][0])
    def test_course_summary_is_bounded_and_not_page_counts(self):
        records=[dict(log_id=i,activity_date_time='today',scoped_student_id=2,activity_description=evidence()) for i in range(2001)]
        with patch.object(rc2d_verdicts,'_access',return_value=10),patch.object(rc2d_verdicts,'fetch_all',return_value=records) as query: result=rc2d_verdicts.report(TEACHER,10,summary=True)
        self.assertTrue(result['truncated']);self.assertEqual(result['valid_records'],2000);self.assertEqual(result['counts']['pass'],2000);self.assertNotIn('items',result);self.assertIn('FETCH FIRST 2001',query.call_args.args[0])
    def test_summary_rejects_cursor(self):
        with patch.object(rc2d_verdicts,'_access',return_value=10):
            with self.assertRaises(ValidationError):rc2d_verdicts.report(TEACHER,10,3,summary=True)
    def test_scoped_sql_real_fixture(self):
        db=sqlite3.connect(':memory:');db.row_factory=sqlite3.Row
        db.executescript('''CREATE TABLE ACTIVITY_LOG(LOG_ID,ACTIVITY_DATE_TIME,ACTIVITY_DESCRIPTION,USER_ID,ACTIVITY_TYPE);CREATE TABLE STUDENT(STUDENT_ID,USER_ID);CREATE TABLE ASSIGNMENT(ASSIGNMENT_ID,COMPONENT_ID,OFFERING_ID);CREATE TABLE ASSIGNMENT_SUBMISSION(ASSIGNMENT_ID,STUDENT_ID,SUBMISSION_VERSION);CREATE TABLE ASSESSMENT_COMPONENT(COMPONENT_ID,SCHEME_ID);CREATE TABLE GRADING_SCHEME(SCHEME_ID,OFFERING_ID);CREATE TABLE QUIZ(QUIZ_ID,COMPONENT_ID,OFFERING_ID);CREATE TABLE QUIZ_ATTEMPT(ATTEMPT_ID,QUIZ_ID,STUDENT_ID);CREATE TABLE QUIZ_GRADING(GRADING_ID,ATTEMPT_ID);CREATE TABLE QUIZ_QUESTION_GRADE(GRADING_ID,QUESTION_ID);INSERT INTO STUDENT VALUES(2,21),(9,22);INSERT INTO ASSIGNMENT VALUES(7,1,NULL),(8,NULL,20);INSERT INTO ASSIGNMENT_SUBMISSION VALUES(7,2,1),(8,2,1);INSERT INTO ASSESSMENT_COMPONENT VALUES(1,1);INSERT INTO GRADING_SCHEME VALUES(1,10);INSERT INTO QUIZ VALUES(5,NULL,10);INSERT INTO QUIZ_ATTEMPT VALUES(9,5,2);INSERT INTO QUIZ_GRADING VALUES(8,9);INSERT INTO QUIZ_QUESTION_GRADE VALUES(8,3);''')
        for i,actor,raw in [(1,21,evidence()),(2,22,evidence()),(3,21,evidence(assignment_id=8)),(4,21,evidence('quiz'))]:db.execute("INSERT INTO ACTIVITY_LOG VALUES(?, '2026-12-02', ?, ?, 'PROGRAMMING_VERDICT_V1')",(i,raw,actor))
        def fetch(sql,params):
            sql=re.sub(r"JSON_VALUE\(al.ACTIVITY_DESCRIPTION, ('[^']+') RETURNING (?:NUMBER|VARCHAR2\(30\)) NULL ON ERROR\)",r'json_extract(al.ACTIVITY_DESCRIPTION, \1)',sql).replace("LOCALTIMESTAMP-INTERVAL '84' DAY","'2026-09-01'").replace('FETCH FIRST 51 ROWS ONLY','LIMIT 51')
            return [{k.lower():v for k,v in dict(r).items()} for r in db.execute(sql,params)]
        try:
            with patch.object(rc2d_verdicts,'_access',return_value=10),patch.object(rc2d_verdicts,'t',side_effect=lambda x:x),patch.object(rc2d_verdicts,'fetch_all',side_effect=fetch):result=rc2d_verdicts.report(TEACHER,10)
            self.assertEqual([r['log_id'] for r in result['items']],[4,1])
        finally:db.close()

class ReuseAndPeerTests(unittest.TestCase):
    def test_practice_only_preview(self):
        src=dict(offering_id=10,assignment_title='Old',assignment_description='Description',submission_mode='ANY',component_id=5,is_practice='N',due_date='old',has_rubric='Y')
        with patch.object(rc2d_reuse,'_offering_access',return_value=20),patch.object(rc2d_reuse,'get_assignment',return_value=src),patch.object(rc2d_reuse,'instructor_owns_offering',return_value=True):out=rc2d_reuse.preview(TEACHER,7,20)
        self.assertEqual(out['mode'],'PRACTICE');self.assertIsNone(out['component_id']);self.assertEqual(out['due_date'],'');self.assertNotIn('has_rubric',out)
    def test_reuse_foreign_source_denied(self):
        with patch.object(rc2d_reuse,'_offering_access',return_value=20),patch.object(rc2d_reuse,'get_assignment',return_value={'offering_id':10}),patch.object(rc2d_reuse,'instructor_owns_offering',return_value=False):
            with self.assertRaises(NotFoundError):rc2d_reuse.preview(TEACHER,7,20)
    def test_student_reuse_route(self):
        req=APIRequestFactory().get('/');force_authenticate(req,user=STUDENT);self.assertEqual(AssignmentReusePreviewView.as_view()(req,assignment_id=7).status_code,403)
    def test_peer_self_denied(self):
        with patch.object(community,'offering_access'),patch.object(community,'oracle_transaction',contextlib.nullcontext),patch.object(community,'fetch_one',return_value=dict(parent_post_id=None,post_status='OPEN',post_kind='DISCUSSION',author_user_id=21)),patch.object(community,'execute') as write:
            with self.assertRaises(PermissionDeniedError):community.create_post(STUDENT,10,{'parent_post_id':7,'body':'feedback','peer_feedback':True})
            write.assert_not_called()
    def test_peer_public_reply(self):
        with patch.object(community,'offering_access'),patch.object(community,'oracle_transaction',contextlib.nullcontext),patch.object(community,'fetch_one',side_effect=[dict(parent_post_id=None,post_status='OPEN',post_kind='DISCUSSION',author_user_id=22),{'n':0}]),patch.object(community,'execute') as write:
            community.create_post(STUDENT,10,{'parent_post_id':7,'body':'feedback','peer_feedback':True})
            self.assertEqual(write.call_args.args[1][-1],'Peer feedback: feedback')
    def test_moderation_audits_in_transaction(self):
        rows=[dict(offering_id=10,parent_post_id=None),dict(offering_id=10,parent_post_id=None,post_status='OPEN')]
        with patch.object(community,'offering_access'),patch.object(community,'oracle_transaction',contextlib.nullcontext),patch.object(community,'fetch_one',side_effect=rows),patch.object(community,'execute',return_value=1),patch('core.audit.log_activity') as audit:
            community.set_topic_status(TEACHER,7,'LOCKED');audit.assert_called_once_with(31,'DISCUSSION_MODERATED','Topic 7: OPEN -> LOCKED')

class ScanAndSessionTests(unittest.TestCase):
    @override_settings(RC2D_UPLOAD_SCAN_REQUIRED=True,RC2D_UPLOAD_SCANNER='')
    def test_required_scanner_unavailable_fails_closed(self):
        with self.assertRaises(BusinessRuleError):quarantine.scan_before_storage(b'fixture')
    def test_scanner_verdict_and_cleanup(self):
        with tempfile.TemporaryDirectory() as d:
            exe=Path(d)/'scanner.exe';exe.write_bytes(b'fixture')
            with override_settings(RC2D_UPLOAD_SCANNER=str(exe),RC2D_UPLOAD_SCAN_REQUIRED=True):
                for code in (0,1,2):
                    seen=[]
                    def run(cmd,**kwargs):
                        seen.append(Path(cmd[1]));self.assertEqual(seen[-1].read_bytes(),b'fixture');self.assertNotIn('ODBC_PASSWORD',kwargs['env']);return Mock(returncode=code)
                    with patch.object(quarantine.subprocess,'run',side_effect=run):
                        if code==0:quarantine.scan_before_storage(b'fixture')
                        else:
                            with self.assertRaises(ValidationError if code==1 else BusinessRuleError):quarantine.scan_before_storage(b'fixture')
                    self.assertFalse(seen[0].exists())
    @override_settings(JWT_ABSOLUTE_SESSION_DAYS=30,JWT_ADMIN_SESSION_DAYS=1)
    def test_absolute_age_in_access_and_refresh_query(self):
        with patch.object(auth_sessions,'fetch_one',return_value=None) as fetch:
            self.assertFalse(auth_sessions.session_is_active(17,str(uuid4())));self.assertIn('CREATED_AT',fetch.call_args.args[0]);self.assertIn("THEN 1 ELSE 30",fetch.call_args.args[0])
        with patch.object(auth_sessions,'oracle_transaction',contextlib.nullcontext),patch.object(auth_sessions,'lock_account',return_value=USER),patch.object(auth_sessions,'fetch_one',return_value=None) as fetch,patch.object(auth_sessions,'mfa_claim_valid',return_value=True):
            with self.assertRaises(auth_sessions.SessionRejected):auth_sessions.rotate_session(USER,'raw',{'sid':str(uuid4()),'sub':'17','gen':0})
            self.assertIn("NUMTODSINTERVAL(1, 'DAY')",fetch.call_args.args[0])
    @override_settings(JWT_ADMIN_REAUTH_MINUTES=15,ADMIN_MFA_REQUIRED=False)
    def test_admin_write_requires_recent_login(self):
        from rest_framework.exceptions import PermissionDenied
        token=create_access_token(USER,sid=str(uuid4()));req=APIRequestFactory().post('/api/academic-suite/whatever/',HTTP_AUTHORIZATION='Bearer '+token)
        with patch.object(authentication,'get_user_by_id',return_value={**USER,'username':'admin','email':'x'}),patch.object(authentication,'session_is_active',return_value=True),patch.object(auth_sessions,'session_is_recent',return_value=False):
            with self.assertRaises(PermissionDenied):authentication.LMSJWTAuthentication().authenticate(req)

if __name__=='__main__':unittest.main()
