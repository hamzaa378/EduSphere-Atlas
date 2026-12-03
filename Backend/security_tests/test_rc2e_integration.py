"""Portable end-to-end local peer-state workflows, actual scope SQL and security guards."""
from security_tests.test_rc2c_security import APIRequestFactory,force_authenticate,override_settings,LMSPrincipal
import tempfile,unittest,sqlite3,json,time,sys
from pathlib import Path
from unittest.mock import patch
from decimal import Decimal
from core import local_state,security_readiness
from core.exceptions import PermissionDeniedError,NotFoundError,ValidationError,BusinessRuleError
from collaboration import assigned_reviews as peer
from collaboration.views import AssignedReviewCreateView,AssignedReviewActionView
from assignments import rc2d_reuse as reuse
from quiz.coding_judge import validate_config,CodingConfigurationError,parse_config
T=LMSPrincipal(31,'teacher','t@example.invalid','INSTRUCTOR','ACTIVE',instructor_id=3)
A=LMSPrincipal(21,'author','a@example.invalid','STUDENT','ACTIVE',student_id=2)
R=LMSPrincipal(22,'reviewer','r@example.invalid','STUDENT','ACTIVE',student_id=3)
X=LMSPrincipal(23,'other','x@example.invalid','STUDENT','ACTIVE',student_id=4)
P={'topic_id':7,'reviewer_student_id':3,'instructions':'Review clarity.'}

class PeerTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.state=Path(tmp.name)/'private.sqlite3';s=override_settings(RC2D_LOCAL_STATE_PATH=str(self.state),RC2E_ASSIGNED_REVIEWS_ENABLED=True);s.enable();self.addCleanup(s.disable)
        # The actual scoped queries use only parameter binding and these tables.
        self.oracle=sqlite3.connect(':memory:');self.addCleanup(self.oracle.close);self.oracle.row_factory=sqlite3.Row
        self.oracle.executescript('''CREATE TABLE LMS_USER(USER_ID,ROLE,ACCOUNT_STATUS);CREATE TABLE STUDENT(STUDENT_ID,USER_ID,STUDENT_STATUS);CREATE TABLE ENROLLMENT(STUDENT_ID,OFFERING_ID,ENROLLMENT_STATUS);CREATE TABLE EDU15_POST(POST_ID,TITLE,BODY,POST_STATUS,OFFERING_ID,PARENT_POST_ID,POST_KIND,AUTHOR_USER_ID);INSERT INTO LMS_USER VALUES(21,'STUDENT','ACTIVE'),(22,'STUDENT','ACTIVE'),(23,'STUDENT','ACTIVE');INSERT INTO STUDENT VALUES(2,21,'ACTIVE'),(3,22,'ACTIVE'),(4,23,'ACTIVE');INSERT INTO ENROLLMENT VALUES(2,10,'ENROLLED'),(3,10,'ENROLLED'),(4,20,'ENROLLED');INSERT INTO EDU15_POST VALUES(7,'Topic','Text to review','OPEN',10,NULL,'DISCUSSION',21),(8,'Other','Foreign content','OPEN',20,NULL,'DISCUSSION',23);''')
        def fetch(sql,params):return [{k.lower():v for k,v in dict(row).items()} for row in self.oracle.execute(sql,params)]
        for name,repl in [('t',lambda x:x),('fetch_all',fetch)]:
            p=patch.object(peer,name,side_effect=repl);p.start();self.addCleanup(p.stop)
        def authorized(user,oid,**kw):
            if oid!=10:raise PermissionDeniedError('Course denied')
        p=patch.object(peer,'offering_access',side_effect=authorized);p.start();self.addCleanup(p.stop)
    def create(self):return peer.assign(T,10,P)['review_id']
    def test_roundtrip(self):
        rid=self.create();self.assertFalse(peer.page(A,10)['items']);self.assertTrue(peer.page(R,10)['items'][0]['can_submit']);self.assertFalse(peer.page(X,10)['items'])
        self.assertEqual(peer.decide(R,10,rid,{'action':'submit','feedback':'Clear example.'})['status'],'SUBMITTED');self.assertEqual(peer.page(A,10)['items'][0]['feedback'],'Clear example.');self.assertFalse(peer.page(R,10)['items'][0]['can_submit'])
    def test_duplicate(self):
        self.create()
        with self.assertRaises(BusinessRuleError):self.create()
    def test_self_review(self):
        with self.assertRaises(ValidationError):peer.assign(T,10,{**P,'reviewer_student_id':2})
    def test_unenrolled_reviewer(self):
        with self.assertRaises(BusinessRuleError):peer.assign(T,10,{**P,'reviewer_student_id':4})
    def test_foreign_topic(self):
        with self.assertRaises(NotFoundError):peer.assign(T,10,{**P,'topic_id':8})
    def test_unrelated_course(self):
        with self.assertRaises(PermissionDeniedError):peer.page(R,20)
    def test_author_cannot_submit(self):
        with self.assertRaises(NotFoundError):peer.decide(A,10,self.create(),{'action':'submit','feedback':'Forged'})
    def test_cancel_and_finality(self):
        rid=self.create();peer.decide(T,10,rid,{'action':'cancel'})
        with self.assertRaises(BusinessRuleError):peer.decide(R,10,rid,{'action':'submit','feedback':'Late'})
    def test_locked_topic_blocks_submission(self):
        rid=self.create();self.oracle.execute("UPDATE EDU15_POST SET POST_STATUS='LOCKED' WHERE POST_ID=7")
        with self.assertRaises(BusinessRuleError):peer.decide(R,10,rid,{'action':'submit','feedback':'Late'})
    def test_enrollment_revocation(self):
        rid=self.create();self.oracle.execute("UPDATE ENROLLMENT SET ENROLLMENT_STATUS='DROPPED' WHERE STUDENT_ID=3")
        with self.assertRaises(BusinessRuleError):peer.decide(R,10,rid,{'action':'submit','feedback':'Late'})
    def test_cannot_mutate_finalized(self):
        rid=self.create();peer.decide(R,10,rid,{'action':'submit','feedback':'First'})
        with self.assertRaises(BusinessRuleError):peer.decide(R,10,rid,{'action':'submit','feedback':'Second'})
        self.assertEqual(peer.page(A,10)['items'][0]['feedback'],'First')
    def test_student_creation_denied_actual_view(self):
        req=APIRequestFactory().post('/',P,format='json');force_authenticate(req,user=R);self.assertEqual(AssignedReviewCreateView.as_view()(req,offering_id=10).status_code,403)
    def test_store_disabled(self):
        with override_settings(RC2D_LOCAL_STATE_PATH=''):
            self.assertFalse(peer.page(R,10)['enabled'])
            with self.assertRaises(BusinessRuleError):self.create()
    def test_malformed_fields(self):
        for value in [{**P,'marks':10},{**P,'topic_id':True},{**P,'instructions':'\ud800'}]:
            with self.assertRaises(ValidationError):peer.assign(T,10,value)
    def test_missing_topic_not_returned(self):
        self.create();self.oracle.execute('DELETE FROM EDU15_POST WHERE POST_ID=7');self.assertEqual(peer.page(T,10)['items'],[])

class RubricTests(unittest.TestCase):
    def copy(self,maximum=3,has=False):
        target={'offering_id':10,'component_id':None,'practice_max_marks':maximum}
        source={'criteria':[{'id':'a','name':'A','max_points':2},{'id':'b','name':'B','max_points':5}]}
        with patch.object(reuse,'get_assignment',return_value=target),patch.object(reuse,'instructor_owns_offering',return_value=True),patch.object(reuse,'_offering_access'),patch('assignments.repository.assignment_has_submissions',return_value=has),patch('assignments.workflows.AssignmentWorkflow.rubric',return_value={'rubric':source}):return reuse.rubric_preview(T,7,8)
    def test_exact_total(self):
        for maximum in (0.02,0.03,3,7,100):
            r=self.copy(maximum);self.assertEqual(sum(Decimal(str(c['max_points'])) for c in r['rubric']['criteria']),Decimal(str(maximum)))
    def test_preserve_equal(self):self.assertEqual([c['max_points'] for c in self.copy(7)['rubric']['criteria']],[2,5])
    def test_target_has_submissions(self):
        with self.assertRaises(ValidationError):self.copy(has=True)
    def test_target_maximum_too_small(self):
        with self.assertRaises(ValidationError):self.copy(.01)
    def test_role_first(self):
        with patch.object(reuse,'get_assignment') as db:
            with self.assertRaises(PermissionDeniedError):reuse.rubric_preview(R,7,8)
            db.assert_not_called()

class SecurityTests(unittest.TestCase):
    @override_settings(AUTH_REDIS_URL='redis://private-secret.invalid',ADMIN_MFA_REQUIRED=True,ADMIN_MFA_SECRETS={'17':'JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP'},RC2D_LOCAL_STATE_PATH='/private/hidden.sqlite3',RC2D_UPLOAD_SCANNER='/private/scanner',RC2D_UPLOAD_SCAN_REQUIRED=True)
    def test_readiness_no_secrets(self):
        value=json.dumps(security_readiness.report());self.assertNotIn('private-secret',value);self.assertNotIn('/private/',value);self.assertNotIn('JBSWY',value);self.assertIn('not_verified',value)
    @override_settings(ADMIN_MFA_REQUIRED=True,ADMIN_MFA_SECRETS={'17':'bad'},AUTH_REDIS_URL='redis://private.invalid')
    def test_mfa_invalid_review(self):self.assertEqual(next(r for r in security_readiness.report()['checks'] if r['key']=='administrator_mfa')['state'],'review')
    def test_hourly_timeline_and_retention(self):
        with tempfile.TemporaryDirectory() as d,override_settings(RC2D_LOCAL_STATE_PATH=str(Path(d)/'private.sqlite3')):
            now=int(time.time());local_state.record_event('auth_rejected',now);local_state.record_event('auth_rejected',now);local_state.record_event('auth_limited',now-9*86400)
            self.assertEqual(local_state.hourly_history(now)[0]['count'],2)
            self.assertEqual(len(local_state.hourly_history(now)),1)
    def test_reject_source_path(self):
        path=Path(local_state.__file__).resolve().parents[2]/'unsafe-test.sqlite3'
        with override_settings(RC2D_LOCAL_STATE_PATH=str(path)):
            with self.assertRaises(ValueError):
                with local_state.connection():pass
        self.assertFalse(path.exists())
    def test_malformed_language_types(self):
        for lang in (True,{},[],1,None):
            with self.assertRaises(CodingConfigurationError):validate_config({'languages':[lang],'tests':[]})
    def test_deep_invalid_json(self):
        with self.assertRaises(CodingConfigurationError):parse_config('['*5000+'0'+']'*5000)
    def test_backup_rehearsal(self):
        sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'scripts'))
        from rc2e_state_rehearsal import rehearse
        with tempfile.TemporaryDirectory() as d,override_settings(RC2D_LOCAL_STATE_PATH=str(Path(d)/'private.sqlite3')):
            local_state.record_event('auth_rejected');p=Path(d);r=rehearse(p/'private.sqlite3',p/'backup.sqlite3',p/'restore.sqlite3');self.assertTrue(r['logical_state_matches']);self.assertEqual(r['oracle_restore'],'NOT_RUN')
            with self.assertRaises(ValueError):rehearse(p/'private.sqlite3',p/'backup.sqlite3',p/'restore2.sqlite3')

if __name__=='__main__':unittest.main()
