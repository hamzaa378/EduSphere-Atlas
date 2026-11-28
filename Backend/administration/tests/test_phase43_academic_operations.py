from datetime import datetime,timedelta
from decimal import Decimal
import unittest,copy
from pathlib import Path
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import Mock
from academic_suite.phase43_policy import (exam_findings,accommodation_preview,late_preview,registrar_csv,closure_report,extend_deadline,legacy_waitlist_report,moderation_report,staff,csv_cell)
from administration.phase43_queue import allocate
from core.exceptions import BusinessRuleError,ValidationError,PermissionDeniedError,NotFoundError
from test_phase41_combined import Repo,ADMIN,STUDENT,OTHER,no_policy

PAIR=dict(exam_id=1,other_exam_id=2,start_time='09:00',end_time='10:00',other_start='09:30',other_end='11:00',shared_students=2,shared_instructors=0,same_offering=0)
SUB=dict(submission_id=4,max_marks=100,due_date=datetime(2026,11,1,12),submitted_at=datetime(2026,11,1,12,1))
PEN=dict(raw_marks=80,percent_per_day=10,maximum_percent=30,grace_minutes=0)
GRADE=dict(enrollment_id=3,admission_no='=1+1',course_code='CS101',section_code='A',grade_code='A',grade_point=9,published_at='2026-11-01 12:00:00')
CLOSE=dict(offering_id=1,offering_status='OPEN',active_enrollments=0,unpublished_grades=1,pending_attempts=2,legacy_waitlisted=0)
MOD=dict(component_id=1,component_type='EXAM',component_name='Final',weight_percentage=100,expected_count=5,recorded_count=5,invalid_count=0,min_mark=60,max_mark=90,mean_mark=75)
DEAD=dict(assignment_id=1,offering_id=3,due_local='2026-11-01T12:00:00.000000',term_end='2026-12-01',offering_status='OPEN',now_local='2026-10-31T12:00:00.000000')
EXT=dict(expected_due_local=DEAD['due_local'],new_due_local='2026-11-03T12:00:00.000000',reason='University approved extension',confirm=True)
class DeadlineRepo:
    def __init__(self):self.data=DEAD.copy();self.writes=[];self.fail=False
    @contextmanager
    def transaction(self):
        before=copy.deepcopy(self.__dict__)
        try:yield
        except Exception:self.__dict__.update(before);raise
    def row(self,aid,lock=False):return self.data
    def update(self,aid,old,new):self.data['due_local']=new;self.writes.append(new)
    def audit(self,*args):
        if self.fail:raise BusinessRuleError('Audit failed')
        self.writes.append(args)
class ExamTests(unittest.TestCase):
    def test_overlap(self):self.assertEqual(exam_findings([PAIR])[0]['kind'],'OVERLAP')
    def test_touch(self):self.assertEqual(exam_findings([{**PAIR,'other_start':'10:00'}]),[])
    def test_unrelated(self):self.assertEqual(exam_findings([{**PAIR,'shared_students':0}]),[])
    def test_unknown(self):self.assertEqual(exam_findings([{**PAIR,'other_end':None}])[0]['kind'],'UNKNOWN_TIME')
    def test_duplicate(self):
        with self.assertRaises(BusinessRuleError):exam_findings([PAIR,PAIR])
    def test_extra(self):
        r=accommodation_preview(dict(exam_id=1,exam_date='2026-11-01',start_time='09:00',end_time='10:00'),30)
        self.assertEqual(r['proposed_end_local'],'2026-11-01T10:30');self.assertTrue(r['read_only'])
    def test_midnight(self):self.assertTrue(accommodation_preview(dict(exam_id=1,exam_date='2026-11-01',start_time='22:00',end_time='23:30'),60)['crosses_midnight'])
    def test_invalid_extra(self):
        for x in (-1,241,True,'30'):
            with self.assertRaises(ValidationError):accommodation_preview({},x)
class PenaltyTests(unittest.TestCase):
    def test_fraction_day(self):self.assertEqual(late_preview(SUB,PEN)['proposed_marks'],'72.00')
    def test_grace(self):self.assertEqual(late_preview(SUB,{**PEN,'grace_minutes':1})['late_days'],0)
    def test_cap(self):self.assertEqual(late_preview({**SUB,'submitted_at':SUB['due_date']+timedelta(days=4)},PEN)['proposed_marks'],'56.00')
    def test_early(self):self.assertEqual(late_preview({**SUB,'submitted_at':SUB['due_date']-timedelta(days=1)},PEN)['late_days'],0)
    def test_invalid(self):
        for change in ({'raw_marks':101},{'raw_marks':True},{'percent_per_day':float('nan')},{'maximum_percent':101},{'grace_minutes':False}):
            with self.assertRaises(ValidationError):late_preview(SUB,{**PEN,**change})
class ExportTests(unittest.TestCase):
    def test_formula(self):self.assertIn("'=1+1",registrar_csv([GRADE]))
    def test_duplicate(self):
        with self.assertRaises(BusinessRuleError):registrar_csv([GRADE,GRADE])
    def test_no_unpublished(self):
        with self.assertRaises(BusinessRuleError):registrar_csv([{**GRADE,'published_at':None}])
    def test_projection(self):self.assertNotIn('hidden_answer',registrar_csv([{**GRADE,'hidden_answer':'SECRET'}]))
    def test_formula_spaces(self):self.assertEqual(csv_cell('  @SUM(1)'),"'  @SUM(1)")
class ReviewTests(unittest.TestCase):
    def test_closure(self):self.assertEqual(closure_report([CLOSE])['review_count'],1)
    def test_clean(self):self.assertEqual(closure_report([{**CLOSE,'offering_status':'COMPLETED','unpublished_grades':0,'pending_attempts':0}])['review_count'],0)
    def test_legacy(self):self.assertTrue(legacy_waitlist_report([dict(enrollment_id=1,offering_id=2,student_id=3,mark_count=0,grade_count=0,attendance_count=0)])['records'][0]['requires_academic_review'])
    def test_moderation(self):self.assertFalse(moderation_report([MOD])['review_required'])
    def test_small_cohort(self):self.assertIsNone(moderation_report([{**MOD,'expected_count':4,'recorded_count':4}])['components'][0]['min_mark'])
    def test_missing(self):self.assertTrue(moderation_report([{**MOD,'recorded_count':4}])['review_required'])
    def test_weights(self):self.assertTrue(moderation_report([{**MOD,'weight_percentage':90}])['review_required'])
class DeadlineTests(unittest.TestCase):
    def test_commit(self):
        r=DeadlineRepo();self.assertEqual(extend_deadline(ADMIN,1,EXT,r,Mock())['scope'],'ENTIRE_OFFERING');self.assertEqual(len(r.writes),2)
    def test_rollback(self):
        r=DeadlineRepo();r.fail=True
        with self.assertRaises(BusinessRuleError):extend_deadline(ADMIN,1,EXT,r,Mock())
        self.assertEqual(r.data,DEAD);self.assertEqual(r.writes,[])
    def test_stale(self):
        r=DeadlineRepo();r.data['due_local']='2026-11-02T12:00:00.000000'
        with self.assertRaises(BusinessRuleError):extend_deadline(ADMIN,1,EXT,r,Mock())
    def test_past(self):
        r=DeadlineRepo();r.data['now_local']=DEAD['due_local']
        with self.assertRaises(BusinessRuleError):extend_deadline(ADMIN,1,EXT,r,Mock())
    def test_term(self):
        with self.assertRaises(BusinessRuleError):extend_deadline(ADMIN,1,{**EXT,'new_due_local':'2027-01-01T12:00:00.000000'},DeadlineRepo(),Mock())
    def test_foreign(self):
        with self.assertRaises(PermissionDeniedError):extend_deadline(SimpleNamespace(role='INSTRUCTOR',is_authenticated=True,user_id=2,instructor_id=4),1,EXT,DeadlineRepo(),lambda *x:False)
    def test_student(self):
        r=Mock()
        with self.assertRaises(PermissionDeniedError):extend_deadline(STUDENT,1,EXT,r,Mock())
        self.assertEqual(r.mock_calls,[])
    def test_confirm(self):
        with self.assertRaises(ValidationError):extend_deadline(ADMIN,1,{**EXT,'confirm':1},DeadlineRepo(),Mock())
class MultiStudentRepo(Repo):
    def history(self,sid,target):
        return [r for r in self.hist if r.get('owner_sid')==sid]
    def enroll(self,sid,oid):
        super().enroll(sid,oid);self.hist[-1]['owner_sid']=sid
class QueueTests(unittest.TestCase):
    def setUp(self):
        self.r=MultiStudentRepo();self.r.targets[3]['occupied']=0;self.r.targets[3]['capacity']=2;self.r.rows=[dict(ticket_id=1,student_id=8,offering_id=3),dict(ticket_id=2,student_id=9,offering_id=3)]
        self.data=dict(expected_head_ticket=1,maximum=2,confirm=True)
    def test_fifo(self):self.assertEqual(allocate(ADMIN,3,self.data,self.r,no_policy)['promoted_ticket_ids'],[1,2])
    def test_limit(self):self.assertEqual(allocate(ADMIN,3,{**self.data,'maximum':1},self.r,no_policy)['promoted_ticket_ids'],[1])
    def test_capacity(self):
        self.r.targets[3]['capacity']=1;self.assertEqual(allocate(ADMIN,3,self.data,self.r,no_policy)['promoted_count'],1)
    def test_stale(self):
        with self.assertRaises(BusinessRuleError):allocate(ADMIN,3,{**self.data,'expected_head_ticket':2},self.r,no_policy)
    def test_rollback(self):
        self.r.fail=True
        with self.assertRaises(BusinessRuleError):allocate(ADMIN,3,self.data,self.r,no_policy)
        self.assertEqual(len(self.r.rows),2);self.assertEqual(self.r.writes,[])
    def test_denied(self):
        with self.assertRaises(PermissionDeniedError):allocate(STUDENT,3,self.data,self.r,no_policy)
    def test_blocked_head(self):
        self.r.targets[3]['window_status']='CLOSED';self.assertTrue(allocate(ADMIN,3,self.data,self.r,no_policy)['blocked_head']);self.assertEqual(len(self.r.rows),2)
class Contracts(unittest.TestCase):
    def test_routes(self):
        s=(Path(__file__).resolve().parents[2]/'academic_suite/urls.py').read_text()
        for name in ('exam-conflicts','published-grades.csv','deadline-extension','grade-moderation','legacy-waitlist-review'):self.assertIn(name,s)
    def test_guard(self):
        s=(Path(__file__).resolve().parents[2]/'academics/registration_extension_repository.py').read_text();self.assertIn('legacy_waitlist_exists(oid) or',s)
    def test_grade_projection(self):
        s=(Path(__file__).resolve().parents[2]/'academic_suite/phase43_repository.py').read_text();self.assertIn('g.PUBLISHED_AT<=SYSTIMESTAMP',s)
if __name__=='__main__':unittest.main()
