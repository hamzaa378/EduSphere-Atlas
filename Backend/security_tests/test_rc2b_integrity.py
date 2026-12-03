"""Portable RC2-B security and reconciliation contracts with real SQL fixtures.
SQLite substitutes Oracle FETCH/NVL/SYSTIMESTAMP syntax; no live DB writes.
"""
import os,sys,types,unittest,sqlite3,re,contextlib
from decimal import Decimal
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace as U
from unittest.mock import Mock,patch
try:
    import pyodbc
except ImportError:
    pyodbc=types.ModuleType('pyodbc');pyodbc.Error=type('DriverError',(Exception,),{});pyodbc.connect=Mock(side_effect=AssertionError('Unexpected DB access'));sys.modules['pyodbc']=pyodbc
os.environ.setdefault('DJANGO_SETTINGS_MODULE','edusphere.settings')
os.environ['DJANGO_SECRET_KEY']='portable-rc2b-test-only-not-deployment';os.environ['JWT_SECRET']='portable-rc2b-signing-only-not-deployment'
import django;django.setup()
from academic_suite import reconciliation as r,phase73_grades as grades
from academics import quiz_visibility as visibility, services as academic
from accounts import admission,views
from core.exceptions import BusinessRuleError,PermissionDeniedError,NotFoundError
from rest_framework.test import APIRequestFactory,force_authenticate
from academic_suite.views import CourseReconciliation

ADMIN=U(role='ADMIN',user_id=1,is_authenticated=True)
STUDENT=U(role='STUDENT',student_id=2,user_id=2,is_authenticated=True)
TEACHER=U(role='INSTRUCTOR',instructor_id=3,user_id=3,is_authenticated=True)
BANDS=[dict(grade_code='F',min_percentage=0,max_percentage='49.99',grade_point=0),dict(grade_code='P',min_percentage=50,max_percentage=100,grade_point=10)]

def cell(**kw):
    return dict(dict(enrollment_id=1,student_id=2,component_id=3,component_name='Test',component_type='OTHER',max_marks=100,weight_percentage=100,mark_id=5,marks_obtained=80,graded_submission_id=None,assignment_id=None,linked_submission_id=None,linked_status=None,rubric_total=None,auto_marks=None,latest_submission_id=None,quiz_id=None,best_attempt_id=None,quiz_marks=None,quiz_max=None,quiz_status=None,quiz_released=1,question_count=1,question_total=80,question_max=100,invalid_questions=0,pending_count=0,published_grade=None,foreign_marks=0),**kw)

class PolicyTests(unittest.TestCase):
    def one(self,**kw):return r.summarize([cell(**kw)],BANDS)[0]
    def test_zero_is_recorded(self):self.assertEqual(self.one(marks_obtained=0)['weighted_percent'],'0.00')
    def test_missing_is_not_zero(self):self.assertIn('MISSING_MARK',self.one(mark_id=None,marks_obtained=None)['blockers'])
    def test_nonfinite_and_overmax(self):
        for value in ('NaN','Infinity',101,-1,True):self.assertIn('INVALID_MARK',self.one(marks_obtained=value)['blockers'])
    def test_invalid_max(self):self.assertIn('INVALID_COMPONENT',self.one(max_marks=0)['blockers'])
    def test_weight_and_cross_course(self):self.assertEqual(set(self.one(weight_percentage=99,foreign_marks=1)['blockers']),{'INVALID_WEIGHT_TOTAL','CROSS_OFFERING_MARK'})
    def test_assignment_link_missing(self):self.assertIn('NO_LINKED_SUBMISSION',self.one(component_type='ASSIGNMENT',assignment_id=8,latest_submission_id=9)['blockers'])
    def test_assignment_offline_advisory(self):self.assertTrue(self.one(component_type='ASSIGNMENT',assignment_id=8)['ready'])
    def test_assignment_review_diff_is_advisory(self):
        a=self.one(component_type='ASSIGNMENT',assignment_id=8,graded_submission_id=9,linked_submission_id=9,linked_status='GRADED',latest_submission_id=10,rubric_total=90)
        self.assertTrue(a['ready']);self.assertEqual(set(a['discrepancies'][0]['flags']),{'OLDER_SUBMISSION_SELECTED','REVIEW_SCORE_DIFFERS'})
    def test_foreign_or_draft_link(self):
        self.assertIn('INVALID_SUBMISSION_LINK',self.one(component_type='ASSIGNMENT',assignment_id=8,graded_submission_id=9)['blockers'])
    def test_quiz_released_and_matching(self):self.assertTrue(self.one(component_type='QUIZ',quiz_id=6,best_attempt_id=8,quiz_marks=80,quiz_max=100,quiz_status='RELEASED')['ready'])
    def test_quiz_provisional_and_mismatch(self):
        a=self.one(component_type='QUIZ',quiz_id=6,best_attempt_id=8,quiz_marks=70,quiz_max=90,question_total=70,question_max=90,quiz_status='REVIEWED',pending_count=1)
        self.assertEqual(set(a['blockers']),{'QUIZ_MARK_MISMATCH','QUIZ_MAXIMUM_MISMATCH','QUIZ_NOT_RELEASED','PROVISIONAL_QUIZ_ATTEMPT'})
    def test_published_mismatch(self):self.assertEqual(self.one(published_grade='F')['blockers'],['PUBLISHED_GRADE_MISMATCH'])
    def test_scale_overlap_and_gap(self):
        for low in (49,51):self.assertIn('INVALID_OR_AMBIGUOUS_GRADE_BAND',r.summarize([cell()], [BANDS[0],{**BANDS[1],'min_percentage':low}])[0]['blockers'])
    def test_round_half_up(self):
        a=r.summarize([cell(max_marks=32,marks_obtained=1)],BANDS)[0];self.assertEqual(a['weighted_percent'],'3.13')
    def test_duplicate_component(self):self.assertIn('DUPLICATE_COMPONENT',r.summarize([cell(),cell()],BANDS)[0]['blockers'])
    def test_student_cannot_access_reconciliation(self):
        with patch.object(r,'fetch_all') as q:
            with self.assertRaises(PermissionDeniedError):r.reconcile(STUDENT,1)
            q.assert_not_called()
    def test_foreign_instructor_denied_before_data(self):
        with patch('academic_suite.services._offering_access',side_effect=PermissionDeniedError('denied')),patch.object(r,'fetch_all') as q:
            with self.assertRaises(PermissionDeniedError):r.reconcile(TEACHER,1)
            q.assert_not_called()
    def test_actual_route_permission(self):
        req=APIRequestFactory().get('/');force_authenticate(req,user=STUDENT)
        self.assertEqual(CourseReconciliation.as_view()(req,offering_id=1).status_code,403)

class SQLFixture(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:');self.db.row_factory=sqlite3.Row;self.db.create_function('NVL',2,lambda a,b:b if a is None else a)
        self.db.executescript('''
        CREATE TABLE ENROLLMENT (ENROLLMENT_ID,STUDENT_ID,OFFERING_ID,ENROLLMENT_STATUS);
        CREATE TABLE GRADING_SCHEME (SCHEME_ID,OFFERING_ID);
        CREATE TABLE ASSESSMENT_COMPONENT (COMPONENT_ID,SCHEME_ID,COMPONENT_NAME,COMPONENT_TYPE,MAX_MARKS,WEIGHT_PERCENTAGE);
        CREATE TABLE STUDENT_MARK (MARK_ID,ENROLLMENT_ID,COMPONENT_ID,MARKS_OBTAINED,GRADED_SUBMISSION_ID);
        CREATE TABLE ASSIGNMENT (ASSIGNMENT_ID,COMPONENT_ID);
        CREATE TABLE ASSIGNMENT_SUBMISSION (SUBMISSION_ID,ASSIGNMENT_ID,STUDENT_ID,SUBMISSION_VERSION,SUBMISSION_STATUS,RUBRIC_TOTAL,AUTO_MARKS);
        CREATE TABLE QUIZ (QUIZ_ID,COMPONENT_ID,ALLOW_MARK_VIEW,CLOSE_AT,MAX_ATTEMPTS);
        CREATE TABLE QUIZ_ATTEMPT (ATTEMPT_ID,QUIZ_ID,STUDENT_ID,ATTEMPT_NO,SUBMITTED_AT);
        CREATE TABLE QUIZ_GRADING (GRADING_ID,ATTEMPT_ID,FINAL_MARKS,MAX_MARKS,GRADING_STATUS,RELEASED_AT);
        CREATE TABLE QUIZ_QUESTION_GRADE (GRADING_ID,QUESTION_ID,MARKS_AWARDED,MAX_MARKS);
        CREATE TABLE QUESTION (QUESTION_ID,QUESTION_TYPE);
        CREATE TABLE COURSE_GRADE (ENROLLMENT_ID,GRADE_CODE);
        CREATE TABLE GRADE_SCALE (GRADE_CODE,MIN_PERCENTAGE,MAX_PERCENTAGE,GRADE_POINT);
        INSERT INTO ENROLLMENT VALUES (1,2,10,'ENROLLED'),(2,3,11,'ENROLLED');
        INSERT INTO GRADING_SCHEME VALUES(1,10),(2,11);
        INSERT INTO ASSESSMENT_COMPONENT VALUES(1,1,'Assignment','ASSIGNMENT',100,50),(2,1,'Quiz','QUIZ',100,50),(3,2,'Other','OTHER',100,100);
        INSERT INTO ASSIGNMENT VALUES(10,1);
        INSERT INTO ASSIGNMENT_SUBMISSION VALUES(20,10,2,1,'GRADED',80,80),(21,10,3,1,'GRADED',100,100);
        INSERT INTO QUIZ VALUES(30,2,'Y','2025-01-01',3);
        INSERT INTO QUIZ_ATTEMPT VALUES(40,30,2,1,'2025-01-01'),(41,30,2,2,'2025-01-02'),(42,30,3,1,'2025-01-01');
        INSERT INTO QUIZ_GRADING VALUES(50,40,70,100,'RELEASED','2025-01-01'),(51,41,90,100,'RELEASED','2025-01-02'),(52,42,100,100,'RELEASED','2025-01-01');
        INSERT INTO QUIZ_QUESTION_GRADE VALUES(50,1,70,100),(51,1,90,100),(52,1,100,100);
        INSERT INTO STUDENT_MARK VALUES(1,1,1,80,20),(2,1,2,90,NULL),(3,2,3,100,NULL);
        INSERT INTO GRADE_SCALE VALUES('F',0,49.99,0),('P',50,100,10);
        ''')
    def tearDown(self):self.db.close()
    def fetch(self,sql,params=()):
        sql=re.sub(r'FETCH FIRST (\d+) ROWS? ONLY',r'LIMIT \1',sql).replace('SYSTIMESTAMP',"'2026-01-01'")
        return [{k.lower():v for k,v in dict(x).items()} for x in self.db.execute(sql,params)]
    def report(self):
        with patch.object(r,'t',side_effect=lambda x:x),patch.object(r,'fetch_all',side_effect=self.fetch):return r.reconcile(ADMIN,10)['students'][0]
    def visible(self):
        with patch.object(visibility,'object_name',side_effect=lambda x:x):predicate=visibility.quiz_marks_visible_sql('q','e')
        return bool(self.fetch('SELECT 1 FROM QUIZ q CROSS JOIN ENROLLMENT e WHERE e.ENROLLMENT_ID=1 AND '+predicate))
    def test_real_query_and_foreign_exclusion(self):self.assertEqual(self.report()['weighted_percent'],'85.00')
    def test_invalid_link(self):
        self.db.execute('UPDATE STUDENT_MARK SET GRADED_SUBMISSION_ID=21 WHERE MARK_ID=1');self.assertIn('INVALID_SUBMISSION_LINK',self.report()['blockers'])
    def test_unreleased_best_is_not_public(self):
        self.assertTrue(self.visible());self.db.execute("UPDATE QUIZ_GRADING SET GRADING_STATUS='REVIEWED' WHERE GRADING_ID=51");self.assertFalse(self.visible());self.assertIn('QUIZ_NOT_RELEASED',self.report()['blockers'])
    def test_mismatched_mark_is_not_public(self):
        self.db.execute('UPDATE STUDENT_MARK SET MARKS_OBTAINED=70 WHERE MARK_ID=2');self.assertFalse(self.visible());self.assertIn('QUIZ_MARK_MISMATCH',self.report()['blockers'])
    def test_provisional_coding(self):
        self.db.execute("UPDATE QUIZ_GRADING SET GRADING_STATUS='AUTO_GRADED' WHERE GRADING_ID=51");self.db.execute("INSERT INTO QUESTION VALUES(1,'CODING')");self.db.execute('UPDATE QUIZ_QUESTION_GRADE SET QUESTION_ID=1 WHERE GRADING_ID=51');self.assertIn('PROVISIONAL_QUIZ_ATTEMPT',self.report()['blockers'])
    def test_question_snapshot_total_mismatch(self):
        self.db.execute('UPDATE QUIZ_QUESTION_GRADE SET MARKS_AWARDED=80 WHERE GRADING_ID=51');self.assertIn('QUIZ_QUESTION_TOTAL_MISMATCH',self.report()['blockers'])
    def test_cross_course_mark(self):
        self.db.execute('INSERT INTO STUDENT_MARK VALUES(4,1,3,100,NULL)');self.assertIn('CROSS_OFFERING_MARK',self.report()['blockers'])

class AdmissionTests(unittest.TestCase):
    def test_atomic_concurrent_limit(self):
        a=admission.Admission();rules=[('identity',10,60)]
        with ThreadPoolExecutor(max_workers=20) as pool:results=list(pool.map(lambda _:a.allow(rules),range(100)))
        self.assertEqual(sum(results),10)
    def test_expiry(self):
        clock=[0];a=admission.Admission(lambda:clock[0]);self.assertTrue(a.allow([('x',1,60)]));self.assertFalse(a.allow([('x',1,60)]));clock[0]=60;self.assertTrue(a.allow([('x',1,60)]))
    def test_no_live_key_eviction(self):
        a=admission.Admission(max_keys=1);self.assertTrue(a.allow([('x',1,60)]));self.assertFalse(a.allow([('y',1,60)]));self.assertFalse(a.allow([('x',1,60)]))
    def test_forwarded_address_ignored(self):self.assertEqual(admission.address(U(META={'REMOTE_ADDR':'::ffff:127.0.0.1','HTTP_X_FORWARDED_FOR':'1.2.3.4'})),'127.0.0.1')
    def test_username_limits_across_addresses(self):
        a=admission.Admission()
        with patch.object(admission,'admission',a):
            for i in range(10):self.assertTrue(views.LoginThrottle().allow_request(U(META={'REMOTE_ADDR':f'192.0.2.{i+1}'},data={'username':' Student '}),None))
            self.assertFalse(views.LoginThrottle().allow_request(U(META={'REMOTE_ADDR':'192.0.2.200'},data={'username':'student'}),None))
    def test_missing_user_still_checks_password(self):
        with patch.object(views,'get_user_by_username',return_value=None),patch.object(views,'_dummy_hash',return_value='hash'),patch.object(views,'check_password',return_value=False) as check,patch.object(admission,'admission',admission.Admission()):
            resp=views.LoginView.as_view()(APIRequestFactory().post('/',{'username':'unknown','password':'wrong'},format='json'));self.assertEqual(resp.status_code,401);check.assert_called_once_with('wrong','hash')

class PublicationTests(unittest.TestCase):
    def setUp(self):
        self.state=dict(calculated_percent=80,band_count=1,proposed_grade='P',published_grade=None,lock_state='UNLOCKED',offering_status='CLOSED',enrollment_status='ENROLLED',total_weight=100,missing_marks=0,semester_id=1,offering_id=10,course_code='C1',student_id=2,approved_grade=None,approved_at=None)
        self.repo=Mock();self.repo.publication.side_effect=lambda eid:dict(self.state);self.repo.reconciliation.return_value=dict(ready=True,blockers=[],weighted_percent='80',proposed_grade='P');self.repo.lock_enrollment.return_value={'enrollment_id':1}
        self.events=[]
        @contextlib.contextmanager
        def tx():
            old=dict(self.state);self.events.append('begin')
            try:yield
            except Exception:self.state=old;self.events.append('rollback');raise
            else:self.events.append('commit')
        self.repo.transaction.side_effect=tx
        self.repo.approve.side_effect=lambda *args:self.state.update(published_grade='P',approved_grade='P')
    def approve(self):return grades.approve(ADMIN,1,dict(confirm=True,expected_percent='80',expected_grade='P',reason='Registrar verified evidence'),self.repo)
    def test_provisional_prevents_publication(self):
        self.repo.reconciliation.return_value=dict(ready=False,blockers=['QUIZ_NOT_RELEASED'],weighted_percent=None,proposed_grade=None)
        with self.assertRaises(BusinessRuleError):self.approve()
        self.repo.approve.assert_not_called();self.assertEqual(self.events[-1],'rollback')
    def test_publication_locks_and_checks_again(self):
        self.assertEqual(self.approve()['published_grade'],'P');self.assertEqual(self.events,['begin','commit']);self.repo.lock_enrollment.assert_called_once_with(1);self.assertEqual(self.repo.reconciliation.call_count,2)
    def test_post_publication_discrepancy_rolls_back(self):
        self.repo.reconciliation.side_effect=[dict(ready=True,blockers=[],weighted_percent='80',proposed_grade='P'),dict(ready=False,blockers=['QUIZ_MARK_MISMATCH'],weighted_percent=None,proposed_grade=None)]
        with self.assertRaises(BusinessRuleError):self.approve()
        self.assertIsNone(self.state['published_grade']);self.assertEqual(self.events[-1],'rollback')
    def test_oracle_total_mismatch_blocks(self):
        self.repo.reconciliation.return_value=dict(ready=True,blockers=[],weighted_percent='81',proposed_grade='P')
        with self.assertRaises(BusinessRuleError):self.approve()
        self.repo.approve.assert_not_called()
    def test_no_lock_no_publication(self):
        self.repo.lock_enrollment.return_value=None
        with self.assertRaises(NotFoundError):self.approve()
        self.repo.publication.assert_not_called()

class MoreSecurityTests(unittest.TestCase):
    def test_oversize_auth_request_rejected_before_parse(self):
        from core.security_headers import PrivateAPIResponseMiddleware
        handler=Mock();request=APIRequestFactory().post('/api/auth/login/',b'x'*17000,content_type='application/json')
        response=PrivateAPIResponseMiddleware(handler)(request)
        self.assertEqual(response.status_code,413);handler.assert_not_called();self.assertIn('no-store',response['Cache-Control'])
    def test_direct_publication_cannot_bypass_governance(self):
        with patch.object(academic,'get_enrollment_context',return_value={'offering_id':10}),patch.object(academic,'publish_grade') as publish:
            with self.assertRaises(BusinessRuleError):academic.GradeService.publish_grade(1,'ADMIN',1)
            publish.assert_not_called()
    def test_official_attempt_requires_release(self):
        from quiz.services import QuizService
        # Actual service rejects before retrieving any grade values.
        with patch('quiz.services.get_attempt_result_context',return_value=dict(student_id=2,submitted_at='2026-01-01',allow_mark_view='Y',review_allowed=1,grading_status='REVIEWED',component_id=5)):
            with self.assertRaises(PermissionDeniedError):QuizService.attempt_result(2,'STUDENT',1)

    def test_credentials_not_coerced(self):
        from accounts.serializers import LoginSerializer, RefreshSerializer
        for payload in ({'username':123,'password':'pass'},{'username':'123','password':123}):
            self.assertFalse(LoginSerializer(data=payload).is_valid())
        self.assertFalse(RefreshSerializer(data={'refresh':123}).is_valid())
