"""Portable RC3-B exchange, recovery and candidate timing regression."""
from security_tests.test_rc2c_security import APIRequestFactory, force_authenticate, LMSPrincipal
from unittest import TestCase
from unittest.mock import Mock,patch
from contextlib import contextmanager,nullcontext
from datetime import datetime,timedelta,timezone
from decimal import Decimal
import sqlite3,re
from core.exceptions import ValidationError,PermissionDeniedError,BusinessRuleError
from quiz import bulk_import as b, rc3b_views as v, rc3b_exchange as x, services as s
from academic_suite.rc3b_accommodations import effective_window,attempt_deadline
T=LMSPrincipal(1,'teacher','t@example.invalid','INSTRUCTOR','ACTIVE',instructor_id=1)
S=LMSPrincipal(2,'student','s@example.invalid','STUDENT','ACTIVE',student_id=2)
OTHER=LMSPrincipal(3,'other','x@example.invalid','INSTRUCTOR','ACTIVE',instructor_id=3)


def row(kind,**kw):return dict(question_type=kind,question_text='Question '+kind,**kw)

class ExchangeTests(TestCase):
    def setUp(self):
        self.rows=[row('NUMERICAL',numeric_rule={'expected_value':'3.14','tolerance':'0.01'}),row('SHORT_TEXT',keywords=['CPU']),row('FILL_BLANK',keywords=['a','a']),row('LONG_TEXT'),row('ORDERING',ordered_items=['first','second']),row('MATCHING',pairs=[{'left':'a','right':'b'},{'left':'c','right':'d'}])]
    def test_all_new_types(self):self.assertEqual(len(b.normalize_import({'questions':self.rows})),6)
    def test_numeric_rejects_invalid(self):
        for n in (True,'NaN','Infinity','1e21','0.00000000001',{},'x'):
            with self.subTest(n=n),self.assertRaises(ValidationError):x.numeric(n)
        with self.assertRaises(ValidationError):x.numeric('-1',tolerance=True)
    def test_numeric_exact(self):self.assertEqual(x.numeric('99999999999999999999.1234567890'),'99999999999999999999.1234567890')
    def test_ambiguous_items(self):
        for r in (row('ORDERING',ordered_items=['X','x']),row('MATCHING',pairs=[{'left':'a','right':'b'},{'left':'A','right':'c'}]),row('SHORT_TEXT',keywords=['x','X']),row('FILL_BLANK',keywords=['a'*201])):
            with self.subTest(r=r),self.assertRaises(ValidationError):b.normalize_import({'questions':[r]})
    def test_utf8_limit(self):
        with self.assertRaises(ValidationError):x.bounded_text('é'*101,200)
    def test_token_caller_and_content_bound(self):
        rows=b.normalize_import({'questions':self.rows});token=b.preview_token(T,rows)
        self.assertNotEqual(token,b.preview_token(OTHER,rows));self.assertNotEqual(token,b.preview_token(T,rows[:-1]))
    def test_preview_and_commit(self):
        svc=Mock();svc.question_bank.return_value=[];svc.create_question.side_effect=[{'question_id':i} for i in range(10,16)]
        with patch.object(b,'QuizService',svc),patch.object(b,'oracle_transaction',nullcontext):
            preview=b.run_import(T,{'questions':self.rows,'dry_run':True});svc.create_question.assert_not_called()
            r=b.run_import(T,{'questions':self.rows,'dry_run':False,'preview_token':preview['preview_token']});self.assertEqual(r['created_ids'],list(range(10,16)))
            self.assertEqual(svc.add_option.call_count,6);self.assertEqual(svc.add_question_keyword.call_count,3);svc.configure_numeric_rule.assert_called_once()
    def test_stale_token_denies_before_write(self):
        svc=Mock();svc.question_bank.return_value=[]
        with patch.object(b,'QuizService',svc):
            with self.assertRaises(ValidationError):b.run_import(T,{'questions':self.rows,'dry_run':False,'preview_token':'0'*64})
            svc.create_question.assert_not_called()
    def test_transaction_failure(self):
        svc=Mock();svc.question_bank.return_value=[];svc.create_question.return_value={'question_id':1};svc.add_option.side_effect=BusinessRuleError('fixture')
        events=[]
        @contextmanager
        def tx():
            events.append('begin')
            try:yield
            except Exception:events.append('rollback');raise
        with patch.object(b,'QuizService',svc),patch.object(b,'oracle_transaction',tx):
            with self.assertRaises(BusinessRuleError):b.run_import(T,{'questions':[self.rows[4]],'dry_run':False})
        self.assertEqual(events,['begin','rollback'])
    def test_export_variant_refused(self):
        with self.assertRaises(BusinessRuleError):x.export_row({'question':{'question_type':'NUMERICAL'},'options':[],'variant_config':{'x':1}})
    def test_export_ordered_roundtrip(self):
        detail={'question':{'question_type':'ORDERING','question_text':'Order values'},'options':[{'option_order':2,'option_text':'b'},{'option_order':1,'option_text':'a'}]}
        with patch.object(v.QuizService,'question_detail',return_value=detail) as get:
            result=v.export_questions(T,{'question_ids':[8],'confirm':True});get.assert_called_once_with('INSTRUCTOR',8,1,1)
        self.assertEqual(result['questions'][0]['ordered_items'],['a','b'])
    def test_export_scope_failure(self):
        with patch.object(v.QuizService,'question_detail',side_effect=PermissionDeniedError('outside')):
            with self.assertRaises(PermissionDeniedError):v.export_questions(T,{'question_ids':[9],'confirm':True})
    def test_export_student_view_denied(self):
        req=APIRequestFactory().post('/',{'question_ids':[9],'confirm':True},format='json');force_authenticate(req,user=S)
        with patch.object(v,'export_questions') as fn:self.assertEqual(v.QuestionExchangeView.as_view()(req).status_code,403);fn.assert_not_called()
    def test_export_confirmation_and_ids(self):
        for payload in ({'question_ids':[1,1],'confirm':True},{'question_ids':[True],'confirm':True},{'question_ids':[1],'confirm':False}):
            with self.assertRaises(ValidationError):v.export_questions(T,payload)

class StatsTests(TestCase):
    def test_relational_scope_and_release(self):
        db=sqlite3.connect(':memory:');self.addCleanup(db.close);db.row_factory=sqlite3.Row
        db.executescript('''CREATE TABLE QUIZ_QUESTION(QUIZ_ID,QUESTION_ID,QUESTION_ORDER,QUESTION_MARKS);INSERT INTO QUIZ_QUESTION VALUES(1,10,1,5),(1,11,2,5),(2,10,1,5);
        CREATE TABLE QUIZ_ATTEMPT(ATTEMPT_ID,QUIZ_ID,STUDENT_ID,SUBMITTED_AT);INSERT INTO QUIZ_ATTEMPT VALUES(1,1,1,'yes'),(2,1,2,'yes'),(3,1,3,'yes'),(4,1,4,'yes'),(5,2,5,'yes'),(6,1,1,'yes');
        CREATE TABLE QUIZ_GRADING(GRADING_ID,ATTEMPT_ID,GRADING_STATUS,RELEASED_AT);INSERT INTO QUIZ_GRADING VALUES(1,1,'RELEASED','yes'),(2,2,'RELEASED','yes'),(3,3,'RELEASED','yes'),(4,4,'REVIEWED',NULL),(5,5,'RELEASED','yes'),(6,6,'RELEASED','yes');
        CREATE TABLE QUIZ_QUESTION_GRADE(GRADING_ID,QUESTION_ID,MARKS_AWARDED,MAX_MARKS);INSERT INTO QUIZ_QUESTION_GRADE VALUES(1,10,5,5),(2,10,3,5),(3,10,1,5),(4,10,0,5),(5,10,0,5),(6,10,3,5),(1,11,4,5);''')
        def all_rows(sql,p):return [{k.lower():val for k,val in dict(r).items()} for r in db.execute(sql.replace('FETCH FIRST 501 ROWS ONLY','LIMIT 501'),p)]
        with patch.object(v,'get_quiz_context',return_value={'offering_id':3}),patch.object(v,'instructor_owns_offering',return_value=True),patch.object(v,'t',side_effect=lambda x:x),patch.object(v,'fetch_all',side_effect=all_rows):
            items=v.question_statistics(T,1)['items'];self.assertEqual(items[0]['sample_count'],4);self.assertEqual(items[0]['distinct_learners'],3);self.assertEqual(items[0]['mean_percent'],'60.00');self.assertIsNone(items[1]['mean_percent'])
    def test_foreign_quiz_denied(self):
        with patch.object(v,'get_quiz_context',return_value={'offering_id':3}),patch.object(v,'instructor_owns_offering',return_value=False),patch.object(v,'fetch_all') as f:
            with self.assertRaises(PermissionDeniedError):v.question_statistics(T,1)
            f.assert_not_called()
    def test_invalid_scores_suppressed(self):
        with patch.object(v,'get_quiz_context',return_value={'offering_id':3}),patch.object(v,'instructor_owns_offering',return_value=True),patch.object(v,'fetch_all',return_value=[dict(question_id=1,question_order=1,question_marks=5,sample_count=3,learners=3,invalid_count=1,mean_marks=7)]):self.assertIsNone(v.question_statistics(T,1)['items'][0]['mean_percent'])

class RecoveryTests(TestCase):
    def test_recover_only_existing_open_attempt(self):
        with patch.object(s,'get_quiz_context',return_value={'offering_id':3}),patch.object(s,'lock_quiz_for_authoring',return_value=True),patch('assignments.repository.student_has_assignment_offering',return_value=True),patch.object(s,'get_pending_attempt_for_student_quiz',return_value={'attempt_id':7,'attempt_no':2}),patch.object(s,'get_attempt_submission_state',return_value={'submission_state':'READY'}),patch.object(s,'start_quiz_attempt') as start,patch.object(s,'_initialize_variants_for_new_attempt') as snapshot:
            result=s.QuizService.start_attempt.__wrapped__(2,2,'STUDENT',1);self.assertEqual(result['attempt_id'],7);self.assertTrue(result['recovered']);start.assert_not_called();snapshot.assert_not_called()
    def test_expired_not_restarted(self):
        with patch.object(s,'get_quiz_context',return_value={'offering_id':3}),patch.object(s,'lock_quiz_for_authoring',return_value=True),patch('assignments.repository.student_has_assignment_offering',return_value=True),patch.object(s,'get_pending_attempt_for_student_quiz',return_value={'attempt_id':7}),patch.object(s,'get_attempt_submission_state',return_value={'submission_state':'DURATION_EXPIRED'}),patch.object(s,'start_quiz_attempt') as start:
            with self.assertRaises(BusinessRuleError):s.QuizService.start_attempt.__wrapped__(2,2,'STUDENT',1)
            start.assert_not_called()
    def test_inactive_enrollment_denied(self):
        with patch.object(s,'get_quiz_context',return_value={'offering_id':3}),patch.object(s,'lock_quiz_for_authoring',return_value=True),patch('assignments.repository.student_has_assignment_offering',return_value=False),patch.object(s,'get_pending_attempt_for_student_quiz') as pending:
            with self.assertRaises(PermissionDeniedError):s.QuizService.start_attempt.__wrapped__(2,2,'STUDENT',1)
            pending.assert_not_called()

class CandidateTimingTests(TestCase):
    def setUp(self):self.start=datetime(2026,12,3,8,tzinfo=timezone.utc);self.close=self.start+timedelta(hours=2)
    def test_extra_minutes_still_respects_close(self):
        w=effective_window(self.start,self.close,60,{'extra_minutes':30,'extended_close':None});self.assertEqual(attempt_deadline(w,self.start+timedelta(hours=1)),self.close)
    def test_explicit_extension(self):
        w=effective_window(self.start,self.close,60,{'extra_minutes':30,'extended_close':self.close+timedelta(hours=2)});self.assertEqual(attempt_deadline(w,self.close),self.close+timedelta(minutes=90))
    def test_invalid_grants(self):
        for g in ({'extra_minutes':True,'extended_close':None},{'extra_minutes':-1,'extended_close':None},{'extra_minutes':0,'extended_close':self.start},{'extra_minutes':0,'extended_close':self.close+timedelta(days=15)}):
            with self.assertRaises(ValidationError):effective_window(self.start,self.close,60,g)
    def test_reject_outside_window(self):
        with self.assertRaises(ValidationError):attempt_deadline(effective_window(self.start,self.close,60),self.close+timedelta(seconds=1))

class GroupContributionTests(TestCase):
    def setUp(self):
        from django.test import override_settings
        from academic_suite import rc3b_group_contributions as c
        self.c=c;self.enterContext(override_settings(RC3B_GROUP_CONTRIBUTIONS_ENABLED=True,EDU73_GRADE_GOVERNANCE_ENABLED=True))
        self.db=sqlite3.connect(':memory:');self.addCleanup(self.db.close);self.db.row_factory=sqlite3.Row
        self.db.execute('CREATE TABLE RC3B_GROUP_CONTRIBUTION(TEAM_ID,STUDENT_ID,ENTRY_NO,CONTRIBUTION_TEXT,ACTOR_USER_ID,CREATED_AT DEFAULT CURRENT_TIMESTAMP,PRIMARY KEY(TEAM_ID,STUDENT_ID,ENTRY_NO))')
        self.db.execute("INSERT INTO RC3B_GROUP_CONTRIBUTION(TEAM_ID,STUDENT_ID,ENTRY_NO,CONTRIBUTION_TEXT,ACTOR_USER_ID) VALUES(9,3,1,'Other member',3)");self.db.commit()
        def query(sql,p):return [{k.lower():v for k,v in dict(r).items()} for r in self.db.execute(sql.replace('FETCH FIRST 201 ROWS ONLY','LIMIT 201'),p)]
        self.enterContext(patch.object(c,'t',side_effect=lambda x:x));self.enterContext(patch.object(c,'fetch_all',side_effect=query));self.enterContext(patch.object(c,'fetch_one',side_effect=lambda sql,p:query(sql,p)[0]));self.enterContext(patch.object(c,'execute',side_effect=lambda sql,p:self.db.execute(sql,p).rowcount))
        self.repo=Mock();self.repo.transaction.side_effect=lambda:self.db;self.repo.team.return_value={'assignment_id':1,'offering_id':5,'team_status':'OPEN','team_name':'Group A'};self.repo.assignment.return_value={'offering_id':5,'component_id':2,'submission_mode':'ANY','web_project_mode':'N','allow_resubmission':'N'};self.repo.members.return_value=[{'student_id':2,'student_name':'A'},{'student_id':3,'student_name':'B'}];self.repo.access.return_value=True;self.repo.owns.side_effect=lambda iid,oid:iid==1 and oid==5;self.repo.open_offering.return_value=True;self.repo.revision.return_value=None;self.repo.consents.return_value=[]
    def test_append_and_scope(self):
        self.assertEqual(self.c.listing(S,9,self.repo)['items'],[])
        r=self.c.append(S,9,{'text':'Implemented tests','expected_count':0,'confirm':True},self.repo);self.assertEqual(len(r['items']),1);self.assertEqual(r['items'][0]['contribution_text'],'Implemented tests');self.assertEqual(len(self.c.listing(T,9,self.repo)['items']),2);self.repo.audit.assert_called_once()
    def test_other_teacher_denied(self):
        with self.assertRaises(PermissionDeniedError):self.c.listing(OTHER,9,self.repo)
        self.c.fetch_all.assert_not_called()
    def test_stale_count_and_rollback(self):
        with self.assertRaises(BusinessRuleError):self.c.append(S,9,{'text':'x','expected_count':1,'confirm':True},self.repo)
        self.repo.audit.side_effect=BusinessRuleError('audit failure')
        with self.assertRaises(BusinessRuleError):self.c.append(S,9,{'text':'x','expected_count':0,'confirm':True},self.repo)
        self.assertEqual(self.c.listing(S,9,self.repo)['items'],[])
    def test_finalized_denied(self):
        self.repo.revision.return_value={'revision_id':4,'project_text':'final'};self.repo.consents.return_value=[{'student_id':2,'revision_id':4,'submission_id':1},{'student_id':3,'revision_id':4,'submission_id':2}]
        with self.assertRaises(BusinessRuleError):self.c.append(S,9,{'text':'x','expected_count':0,'confirm':True},self.repo)
    def test_disabled_candidate(self):
        from django.test import override_settings
        with override_settings(RC3B_GROUP_CONTRIBUTIONS_ENABLED=False):
            self.assertFalse(self.c.listing(S,9,self.repo)['enabled']);self.c.fetch_all.assert_not_called()
            with self.assertRaises(BusinessRuleError):self.c.append(S,9,{'text':'x','expected_count':0,'confirm':True},self.repo)
    def test_instructor_cannot_write(self):
        with self.assertRaises(PermissionDeniedError):self.c.append(T,9,{'text':'x','expected_count':0,'confirm':True},self.repo)
