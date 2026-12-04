"""RC3-E portable policies, authorization and transactional relational fixtures."""
from security_tests.test_rc2c_security import APIRequestFactory,force_authenticate,LMSPrincipal,override_settings
from unittest import TestCase
from unittest.mock import patch,Mock
from contextlib import contextmanager,ExitStack
from datetime import datetime,timedelta,timezone
import sqlite3,re,tempfile,pathlib
from core.exceptions import BusinessRuleError,PermissionDeniedError,ValidationError,NotFoundError
from insights import rc3e_student_plan as plan
from insights.views import StudentActionPlanView
from collaboration import rc3e_peer as peer,rc3e_subscriptions as follows
from collaboration.rc3e_views import PracticeReviewsView,PracticeReviewView,TopicFollowsView

AUTHOR=LMSPrincipal(10,'a','a@example.invalid','STUDENT','ACTIVE',1)
REVIEWER=LMSPrincipal(20,'b','b@example.invalid','STUDENT','ACTIVE',2)
OTHER=LMSPrincipal(30,'c','c@example.invalid','STUDENT','ACTIVE',3)
TEACHER=LMSPrincipal(40,'t','t@example.invalid','INSTRUCTOR','ACTIVE',None,4)
ADMIN=LMSPrincipal(50,'x','x@example.invalid','ADMIN','ACTIVE')
NOW=datetime(2026,12,4,tzinfo=timezone.utc)
COURSE=dict(offering_id=7,course_code='DB',course_name='Databases',total_lessons=8,completed_lessons=3,weekly_minutes=120)
def event(**kw):return dict(dict(id='ASSIGNMENT:1',kind='ASSIGNMENT',title='SQL task',offering_id=7,at=(NOW+timedelta(days=2)).isoformat(),is_practice=False,progress='NO_SUBMISSION_RECORDED'),**kw)
def past(**kw):return dict(dict(activity_id=2,kind='QUIZ',title='Past quiz',offering_id=7,deadline=(NOW-timedelta(days=2)).isoformat(),is_practice='N',progress='STARTED_OR_DRAFT'),**kw)
def build(events=None,history=None,course=COURSE,**kw):return plan.build({'courses':[course]},{'events':[event()] if events is None else events},{'items':[past()] if history is None else history,**kw},{7},NOW)

class PlanTests(TestCase):
    def test_priority_and_counts(self):
        r=build();self.assertEqual([a['reason'] for a in r['actions']],['UPCOMING','REVIEW_PAST_DEADLINE']);self.assertEqual((r['courses'][0]['due_7_days'],r['courses'][0]['past_due_review'],r['courses'][0]['recorded_completed']),(1,1,3))
    def test_excludes_practice_submitted_open_and_outside_window(self):
        self.assertEqual(build([event(is_practice=True),event(progress='SUBMISSION_RECORDED'),event(kind='QUIZ_OPEN'),event(at=(NOW+timedelta(days=8)).isoformat())],[past(is_practice='Y'),past(progress='SUBMISSION_RECORDED')])['actions'],[])
    def test_cutoffs_inclusive(self):self.assertEqual(len(build([event(at=(NOW+timedelta(days=7)).isoformat())],[past(deadline=(NOW-timedelta(days=14)).isoformat())])['actions']),2)
    def test_dedup_and_no_extra_fields(self):
        r=build([event(hidden='secret'),event()],[past()]);self.assertEqual(len(r['actions']),2);self.assertNotIn('hidden',r['actions'][0])
    def test_foreign_scope(self):
        with self.assertRaises(BusinessRuleError):build([event(offering_id=8)],[])
    def test_invalid_counts(self):
        with self.assertRaises(BusinessRuleError):build(course={**COURSE,'completed_lessons':9})
    def test_naive_timestamp(self):
        with self.assertRaises(BusinessRuleError):build([event(at='2026-12-04T00:00:00')],[])
    def test_truncation_flag(self):self.assertTrue(build(has_more=True)['partial'])
    def test_action_limit(self):
        r=build([event(id='ASSIGNMENT:'+str(i)) for i in range(1,31)],[]);self.assertTrue(r['partial']);self.assertEqual(len(r['actions']),25);self.assertEqual(r['courses'][0]['due_7_days'],30)
    def test_student_only(self):
        with patch.object(plan,'dashboard') as load,self.assertRaises(PermissionDeniedError):plan.report(TEACHER)
        load.assert_not_called()
    def test_recheck_membership(self):
        with patch.object(plan,'_course_ids',side_effect=[[7],[]]),patch.object(plan,'dashboard',return_value={'courses':[COURSE]}),patch.object(plan,'schedule'),patch.object(plan,'enrich_student_schedule',return_value={'events':[]}),patch.object(plan,'historical_tasks',return_value={'items':[]}),self.assertRaises(BusinessRuleError):plan.report(AUTHOR)
    def test_bound_source_scope(self):
        with patch.object(plan,'_course_ids',return_value=list(range(1,102))),patch.object(plan,'dashboard') as load,self.assertRaises(BusinessRuleError):plan.report(AUTHOR)
        load.assert_not_called()
    def test_view_permissions_and_headers(self):
        for u in (TEACHER,ADMIN):
            req=APIRequestFactory().get('/');force_authenticate(req,user=u);self.assertEqual(StudentActionPlanView.as_view()(req).status_code,403)
        req=APIRequestFactory().get('/');force_authenticate(req,user=AUTHOR)
        with patch.object(plan,'report',return_value={'actions':[]}):r=StudentActionPlanView.as_view()(req);self.assertEqual(r.status_code,200);self.assertIn('no-store',r['Cache-Control'])

class PeerTests(TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:');self.db.row_factory=sqlite3.Row;self.db.execute('CREATE TABLE RC3E_PRACTICE_REVIEW(REVIEW_ID INTEGER PRIMARY KEY,OFFERING_ID INT,ASSIGNMENT_ID INT,SUBMISSION_ID INT,AUTHOR_ID INT,REVIEWER_ID INT,SOURCE_SHA256 TEXT,STATUS TEXT,CLARITY INT,REASONING INT,COMPLETENESS INT,FEEDBACK TEXT,UNIQUE(ASSIGNMENT_ID,AUTHOR_ID))');self.db.execute('CREATE TABLE ENROLLMENT(OFFERING_ID INT,STUDENT_ID INT,ENROLLMENT_STATUS TEXT)');self.db.executemany('INSERT INTO ENROLLMENT VALUES(7,?,\'ENROLLED\')',[(1,),(2,),(3,)])
        self.db.execute('CREATE TABLE ASSIGNMENT_SUBMISSION(ASSIGNMENT_ID INT,STUDENT_ID INT,SUBMISSION_ID INT,SUBMISSION_KIND TEXT,SUBMISSION_STATUS TEXT,SUBMISSION_TEXT TEXT)');self.db.execute("INSERT INTO ASSIGNMENT_SUBMISSION VALUES(5,1,11,'TEXT','SUBMITTED','Example solution')");self.db.commit();self.stack=ExitStack();self.addCleanup(self.stack.close);self.addCleanup(self.db.close)
        def adapt(sql):return re.sub(r' FETCH FIRST (\d+) ROWS ONLY',r' LIMIT \1',sql.replace(' FOR UPDATE','').replace('DBMS_LOB.SUBSTR(SUBMISSION_TEXT,4000,1)','SUBSTR(SUBMISSION_TEXT,1,4000)').replace('DBMS_LOB.GETLENGTH(SUBMISSION_TEXT)','LENGTH(SUBMISSION_TEXT)'))
        def one(sql,args=()):
            if 'NEXTVAL' in sql:return {'id':1}
            r=self.db.execute(adapt(sql),args).fetchone();return {k.lower():r[k] for k in r.keys()} if r else None
        def allrows(sql,args=()):return [{k.lower():r[k] for k in r.keys()} for r in self.db.execute(adapt(sql),args)]
        @contextmanager
        def tx():
            with self.db:yield
        def access(u,oid,**kw):
            if oid!=7 or u==ADMIN or u.role=='STUDENT' and not peer.active(oid,u.student_id):raise PermissionDeniedError('denied')
        self.stack.enter_context(override_settings(RC3E_PRACTICE_REVIEW_ENABLED=True));self.audit=Mock();self.assignment={'offering_id':7,'component_id':None,'submission_mode':'ANY','web_project_mode':'N'}
        for name,value in {'t':lambda x:x,'fetch_one':one,'fetch_all':allrows,'execute':lambda s,a:self.db.execute(s,a).rowcount,'oracle_transaction':tx,'offering_access':access,'get_assignment':lambda aid:self.assignment if aid==5 else None,'lock_assignment_for_submission':lambda aid:True,'audit':self.audit}.items():self.stack.enter_context(patch.object(peer,name,value))
    def offer(self):return peer.offer(AUTHOR,7,{'assignment_id':5,'submission_id':11,'confirm':True})
    def assign(self):self.offer();return peer.action(TEACHER,7,1,{'action':'assign','reviewer_id':2})
    def feedback(self):return {'action':'submit','clarity':4,'reasoning':5,'completeness':3,'feedback':'Good evidence','confirm':True}
    def test_full_lifecycle_and_minimized_projection(self):
        self.assertEqual(self.assign()['status'],'ASSIGNED');detail=peer.detail(REVIEWER,7,1);self.assertEqual(detail['text'],'Example solution');self.assertNotIn('author_id',detail);self.assertNotIn('submission_id',detail);self.assertNotIn('source_sha256',detail);self.assertNotIn('text',peer.listing(REVIEWER,7)['items'][0]);peer.action(REVIEWER,7,1,self.feedback());a=peer.detail(AUTHOR,7,1);self.assertEqual(a['feedback'],'Good evidence');self.assertNotIn('reviewer_id',a);self.assertNotIn('text',peer.detail(REVIEWER,7,1))
    def test_no_self_review(self):
        self.offer()
        with self.assertRaises(ValidationError):peer.action(TEACHER,7,1,{'action':'assign','reviewer_id':1})
    def test_unrelated_student_denied(self):
        self.assign();self.assertEqual(peer.listing(OTHER,7)['items'],[])
        with self.assertRaises(NotFoundError):peer.detail(OTHER,7,1)
    def test_other_submission_denied(self):
        with self.assertRaises(NotFoundError):peer.offer(REVIEWER,7,{'assignment_id':5,'submission_id':11,'confirm':True})
    def test_requires_consent(self):
        with self.assertRaises(ValidationError):peer.offer(AUTHOR,7,{'assignment_id':5,'submission_id':11,'confirm':False})
    def test_official_and_web_denied(self):
        for field,value in [('component_id',6),('web_project_mode','Y'),('submission_mode','CODE_ONLY')]:
            old=self.assignment[field];self.assignment[field]=value
            with self.assertRaises(NotFoundError):self.offer()
            self.assignment[field]=old
    def test_withdraw_revokes_future_access(self):
        self.assign();peer.action(AUTHOR,7,1,{'action':'withdraw'});self.assertNotIn('text',peer.detail(REVIEWER,7,1))
        with self.assertRaises(PermissionDeniedError):peer.action(REVIEWER,7,1,self.feedback())
    def test_source_change_rejected(self):
        self.assign();self.db.execute("UPDATE ASSIGNMENT_SUBMISSION SET SUBMISSION_TEXT='changed'");self.db.commit()
        with self.assertRaises(BusinessRuleError):peer.detail(REVIEWER,7,1)
    def test_inactive_author_no_text(self):
        self.assign();self.db.execute("UPDATE ENROLLMENT SET ENROLLMENT_STATUS='DROPPED' WHERE STUDENT_ID=1");self.db.commit();self.assertNotIn('text',peer.detail(REVIEWER,7,1))
        with self.assertRaises(PermissionDeniedError):peer.action(REVIEWER,7,1,self.feedback())
    def test_final_feedback_not_overwritten(self):
        self.assign();peer.action(REVIEWER,7,1,self.feedback())
        with self.assertRaises(PermissionDeniedError):peer.action(REVIEWER,7,1,self.feedback())
    def test_audit_failure_rolls_back(self):
        self.audit.side_effect=RuntimeError('fixture')
        with self.assertRaises(RuntimeError):self.offer()
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM RC3E_PRACTICE_REVIEW').fetchone()[0],0)
    def test_foreign_course_denied(self):
        self.assign()
        with self.assertRaises(PermissionDeniedError):peer.detail(REVIEWER,8,1)
    def test_duplicate_offer(self):
        self.offer()
        with self.assertRaises(BusinessRuleError):self.offer()
    def test_feedback_validation(self):
        for k,v in [('clarity',True),('reasoning',6),('completeness',0),('feedback',''),('feedback','é'*1001),('confirm',False)]:
            with self.assertRaises(ValidationError):peer.feedback({**self.feedback(),k:v})
    @override_settings(RC3E_PRACTICE_REVIEW_ENABLED=False)
    def test_disabled_no_candidate_reads(self):
        with patch.object(peer,'scoped') as query:self.assertFalse(peer.listing(AUTHOR,7)['enabled']);query.assert_not_called()
    def test_permissions(self):
        req=APIRequestFactory().post('/',{},format='json');force_authenticate(req,user=TEACHER);self.assertEqual(PracticeReviewsView.as_view()(req,offering_id=7).status_code,403)
        req=APIRequestFactory().get('/');force_authenticate(req,user=ADMIN);self.assertEqual(PracticeReviewView.as_view()(req,offering_id=7,review_id=1).status_code,403)

class FollowTests(TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.stack=ExitStack();self.addCleanup(self.stack.close);self.path=pathlib.Path(self.temp.name)/'state.sqlite3'
        self.stack.enter_context(override_settings(RC2D_LOCAL_STATE_PATH=str(self.path),RC3E_TOPIC_FOLLOWS_ENABLED=True));self.stack.enter_context(patch.object(follows,'offering_access',side_effect=lambda u,oid:True if oid==7 else (_ for _ in ()).throw(PermissionDeniedError('foreign'))));self.stack.enter_context(patch.object(follows,'fetch_one',side_effect=lambda s,a:{'post_id':1} if a==(7,1) else None));self.stack.enter_context(patch.object(follows,'fetch_all',side_effect=lambda s,a:[{'post_id':1,'title':'Topic','post_status':'OPEN','reply_count':3}] if a==(7,1) else []))
    def test_follow_idempotent_and_private(self):
        for _ in range(2):follows.change(AUTHOR,7,1,{'following':True})
        self.assertEqual(len(follows.list_follows(AUTHOR,7)['items']),1);self.assertEqual(follows.list_follows(REVIEWER,7)['items'],[]);follows.change(AUTHOR,7,1,{'following':False});self.assertEqual(follows.list_follows(AUTHOR,7)['items'],[])
    def test_unknown_topic_denied(self):
        with self.assertRaises(NotFoundError):follows.change(AUTHOR,7,2,{'following':True})
    def test_foreign_course_denied(self):
        with self.assertRaises(PermissionDeniedError):follows.list_follows(AUTHOR,8)
    def test_strict_boolean(self):
        with self.assertRaises(ValidationError):follows.change(AUTHOR,7,1,{'following':'true'})
    def test_expired_entry(self):
        follows.change(AUTHOR,7,1,{'following':True})
        with follows.local_state.connection() as db:db.execute('UPDATE topic_follow_v1 SET updated=1')
        self.assertEqual(follows.list_follows(AUTHOR,7)['items'],[])
    @override_settings(RC3E_TOPIC_FOLLOWS_ENABLED=False)
    def test_disabled_store_not_opened(self):
        self.assertFalse(follows.list_follows(AUTHOR,7)['enabled']);self.assertFalse(self.path.exists())
    def test_no_admin_follows(self):
        req=APIRequestFactory().get('/');force_authenticate(req,user=ADMIN);self.assertEqual(TopicFollowsView.as_view()(req,offering_id=7).status_code,403)
