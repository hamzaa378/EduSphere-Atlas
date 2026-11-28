import copy, unittest
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from academic_suite.phase47_services import academic_record, hold_status, change_hold, MAX_RECORDS
from academics.registration_eligibility import evaluate, normalize_policy
from administration.operations_policy import classify_snapshot, PHASE15_TABLES
from core.exceptions import ValidationError, BusinessRuleError, PermissionDeniedError, NotFoundError

ADMIN=SimpleNamespace(role='ADMIN',user_id=1,is_authenticated=True)
STUDENT=SimpleNamespace(role='STUDENT',student_id=5,user_id=2,is_authenticated=True)
STAFF=SimpleNamespace(role='INSTRUCTOR',instructor_id=4,user_id=3,is_authenticated=True)
ROW={'enrollment_id':44,'course_id':1,'semester_id':2,'credits':'3','grade_point':'9','enrollment_status':'COMPLETED','course_code':'CS1','course_name':'Computing','semester_name':'Fall','academic_year':'2026','section_code':'A','grade_code':'A','published_at':'2026-11-26 12:00:00'}
PAYLOAD={'active':True,'category':'ACADEMIC','reason':'Academic review required','expected_revision':0,'confirm':True}
class Repo:
    def __init__(self):self.rows=[ROW.copy()];self.holds={};self.audits=[];self.fail=False;self.locked=False;self.profile_calls=[]
    def profile(self,sid):
        self.profile_calls.append(sid)
        return {'student_id':5,'admission_no':'S5','student_name':'Example','program_name':'CS','secret':'not projected'} if sid==5 else None
    def published(self,sid):return copy.deepcopy(self.rows)
    def exists(self,sid,term,lock=False):self.locked=lock;return (sid,term)==(5,2)
    def hold(self,sid,term):return self.holds.get((sid,term))
    def save(self,sid,term,active,category,reason,expected,actor):self.holds[sid,term]={'status':'ACTIVE' if active else 'RELEASED','category':category,'reason':reason,'revision':expected+1}
    def audit(self,*args):
        if self.fail:raise BusinessRuleError('Audit failed')
        self.audits.append(args)
    @contextmanager
    def transaction(self):
        before=copy.deepcopy((self.holds,self.audits))
        try:yield
        except Exception:self.holds,self.audits=before;raise
class Records(unittest.TestCase):
    def setUp(self):self.r=Repo()
    def test_self(self):
        d=academic_record(STUDENT,self.r);self.assertEqual(d['semesters'][0]['illustrative_weighted_mean'],'9.00');self.assertFalse(d['official_transcript']);self.assertNotIn('secret',d['student'])
    def test_admin(self):self.assertEqual(academic_record(ADMIN,self.r,5)['published_record_count'],1)
    def test_student_foreign(self):
        with self.assertRaises(PermissionDeniedError):academic_record(STUDENT,self.r,6)
        self.assertEqual(self.r.profile_calls,[])
    def test_staff_denied(self):
        with self.assertRaises(PermissionDeniedError):academic_record(STAFF,self.r,5)
    def test_missing(self):
        with self.assertRaises(NotFoundError):academic_record(ADMIN,self.r,6)
    def test_empty(self):self.r.rows=[];self.assertEqual(academic_record(STUDENT,self.r)['semesters'],[])
    def test_bound(self):
        self.r.rows=[ROW]*(MAX_RECORDS+1)
        with self.assertRaises(BusinessRuleError):academic_record(STUDENT,self.r)
    def test_duplicate_enrollment(self):
        self.r.rows.append(ROW.copy())
        with self.assertRaises(BusinessRuleError):academic_record(STUDENT,self.r)
    def test_same_course_duplicate_suppressed(self):
        self.r.rows.append(dict(ROW,enrollment_id=108));d=academic_record(STUDENT,self.r);self.assertEqual(d['same_term_duplicate_course_groups'],1);self.assertIsNone(d['semesters'][0]['illustrative_weighted_mean'])
    def test_retake_different_semester(self):
        self.r.rows.append(dict(ROW,enrollment_id=108,semester_id=3));self.assertEqual(academic_record(STUDENT,self.r)['same_term_duplicate_course_groups'],0)
    def test_weighted(self):
        self.r.rows.append(dict(ROW,enrollment_id=108,course_id=2,credits='1',grade_point='5'));self.assertEqual(academic_record(STUDENT,self.r)['semesters'][0]['illustrative_weighted_mean'],'8.00')
    def test_unpublished(self):
        self.r.rows[0]['published_at']=None
        with self.assertRaises(BusinessRuleError):academic_record(STUDENT,self.r)
    def test_dropped(self):
        self.r.rows[0]['enrollment_status']='DROPPED'
        with self.assertRaises(BusinessRuleError):academic_record(STUDENT,self.r)
    def test_bad_grade(self):
        self.r.rows[0]['grade_point']='11'
        with self.assertRaises(ValidationError):academic_record(STUDENT,self.r)
class Holds(unittest.TestCase):
    def setUp(self):self.r=Repo()
    def apply(self,**kw):return change_hold(ADMIN,5,2,dict(PAYLOAD,**kw),self.r)
    def test_default(self):self.assertEqual(hold_status(STUDENT,2,self.r)['revision'],0)
    def test_place(self):
        d=self.apply();self.assertTrue(d['active']);self.assertEqual(d['revision'],1);self.assertTrue(self.r.locked);self.assertEqual(len(self.r.audits),1)
    def test_student_privacy(self):
        self.apply();d=hold_status(STUDENT,2,self.r);self.assertTrue(d['active']);self.assertNotIn('reason',d)
    def test_admin_reason(self):self.apply();self.assertEqual(hold_status(ADMIN,2,self.r,5)['reason'],PAYLOAD['reason'])
    def test_release(self):
        self.apply();d=self.apply(active=False,expected_revision=1);self.assertFalse(d['active']);self.assertEqual(d['revision'],2);self.assertIsNone(hold_status(STUDENT,2,self.r)['category'])
    def test_release_absent(self):
        with self.assertRaises(BusinessRuleError):self.apply(active=False)
    def test_stale(self):
        self.apply()
        with self.assertRaises(BusinessRuleError):self.apply()
    def test_denied(self):
        for user in (STUDENT,STAFF):
            with self.assertRaises(PermissionDeniedError):change_hold(user,5,2,PAYLOAD,self.r)
        self.assertEqual(self.r.holds,{})
    def test_missing(self):
        with self.assertRaises(NotFoundError):hold_status(ADMIN,2,self.r,8)
    def test_confirmation(self):
        with self.assertRaises(ValidationError):self.apply(confirm=False)
    def test_bad_category(self):
        with self.assertRaises(ValidationError):self.apply(category='UNKNOWN')
    def test_bad_active(self):
        with self.assertRaises(ValidationError):self.apply(active=1)
    def test_byte_bound(self):
        with self.assertRaises(ValidationError):self.apply(reason='😀'*200)
    def test_audit_rollback(self):
        self.r.fail=True
        with self.assertRaises(BusinessRuleError):self.apply()
        self.assertEqual(self.r.holds,{})
    def test_policy_blocker(self):
        target={'offering_id':1,'course_id':2,'semester_id':3,'credits':'3'}
        self.assertIn('REGISTRATION_HOLD',evaluate(target,[],{'_registration_hold':True})['policy_blockers'])
        self.assertNotIn('REGISTRATION_HOLD',evaluate(target,[],{'_registration_hold':False})['policy_blockers'])
    def test_config_cannot_override(self):
        with self.assertRaises(ValidationError):normalize_policy({'_registration_hold':False})
    def test_invalid_internal_flag(self):
        with self.assertRaises(ValidationError):evaluate({},[],{'_registration_hold':'false'})
class Contracts(unittest.TestCase):
    root=Path(__file__).resolve().parents[3]
    def test_health(self):
        opts=dict(extension=True,queue_visible=True,academic=True,academic_visible=True,holds=True,holds_visible=True)
        self.assertEqual(classify_snapshot(62,0,PHASE15_TABLES,**opts)['status'],'PASS');opts['holds_visible']=False;self.assertEqual(classify_snapshot(62,0,PHASE15_TABLES,**opts)['status'],'REVIEW')
    def test_queries(self):
        s=(self.root/'Backend/academic_suite/phase47_repository.py').read_text();self.assertIn('WHERE e.STUDENT_ID=? AND g.PUBLISHED_AT<=SYSTIMESTAMP',s);self.assertIn('REVISION=?',s)
    def test_routes(self):
        s=(self.root/'Backend/academic_suite/urls.py').read_text();self.assertIn('p47.MyAcademicRecord.as_view()',s);self.assertIn('p47.AdminHold.as_view()',s)
if __name__=='__main__':unittest.main()
