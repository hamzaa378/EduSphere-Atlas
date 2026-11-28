import unittest
from types import SimpleNamespace
from unittest.mock import Mock
from pathlib import Path
from academics.registration_eligibility import evaluate, preview, normalize_policy
from academics.registration_config import parse_config, policy_for
from administration.roster_import import parse_roster, roster
from administration.registration_demand import project, report
from administration.bulk_enrollment import process
from core.exceptions import ValidationError, PermissionDeniedError, BusinessRuleError
from test_phase38_institutional import FakeRepo, ADMIN, SECRET, PAYLOAD

STUDENT=SimpleNamespace(role='STUDENT',student_id=8,is_authenticated=True)
TARGET=dict(offering_id=3,course_id=10,semester_id=2,credits='3.5',slot_day='MONDAY',start_time='09:00',end_time='10:00',offering_status='OPEN',window_status='OPEN',capacity=20,occupied=2)
ACTIVE=dict(offering_id=4,course_id=11,semester_id=2,credits='3.0',slot_day='MONDAY',start_time='09:30',end_time='10:30',offering_status='OPEN',enrollment_status='ENROLLED')
PRIOR=dict(offering_id=5,course_id=12,semester_id=1,credits='4',enrollment_status='COMPLETED',prior_term=1,grade_point='7.5')
ROW=dict(offering_id=3,course_code='CS101',section_code='A',offering_status='OPEN',capacity=10,occupied=8,waitlisted=5)

class Eligibility(unittest.TestCase):
    def test_advisory_default(self):
        r=evaluate(TARGET,[ACTIVE],{});self.assertEqual(r['clashing_offerings'],[4]);self.assertEqual(r['policy_blockers'],[]);self.assertEqual(r['projected_credits'],'6.5')
    def test_credit_boundary(self):
        self.assertEqual(evaluate(TARGET,[ACTIVE],{'credit_limit':'6.5'})['policy_blockers'],[])
        self.assertIn('CREDIT_LIMIT',evaluate(TARGET,[ACTIVE],{'credit_limit':'6.49'})['policy_blockers'])
    def test_duplicate(self):self.assertIn('DUPLICATE_COURSE',evaluate(TARGET,[{**ACTIVE,'course_id':10}],{'prevent_duplicate':True})['policy_blockers'])
    def test_clash(self):self.assertIn('TIMETABLE_CLASH',evaluate(TARGET,[ACTIVE],{'prevent_clash':True})['policy_blockers'])
    def test_touching(self):self.assertFalse(evaluate(TARGET,[{**ACTIVE,'start_time':'10:00'}],{'prevent_clash':True})['policy_blockers'])
    def test_missing_slot(self):self.assertIn('TIMETABLE_UNVERIFIABLE',evaluate(TARGET,[{**ACTIVE,'slot_day':None}],{'prevent_clash':True})['policy_blockers'])
    def test_prior_grade(self):self.assertFalse(evaluate(TARGET,[PRIOR],{'prerequisites':{'12':'7.5'}})['policy_blockers'])
    def test_insufficient_grade(self):self.assertIn('PREREQUISITES_MISSING',evaluate(TARGET,[PRIOR],{'prerequisites':{'12':'8'}})['policy_blockers'])
    def test_non_prior(self):self.assertTrue(evaluate(TARGET,[{**PRIOR,'prior_term':0}],{'prerequisites':{'12':'7'}})['missing_prerequisite_ids'])
    def test_unpublished(self):self.assertTrue(evaluate(TARGET,[{**PRIOR,'grade_point':None}],{'prerequisites':{'12':'7'}})['missing_prerequisite_ids'])
    def test_corequisite(self):self.assertFalse(evaluate(TARGET,[ACTIVE],{'corequisites':[11]})['missing_corequisite_ids']);self.assertEqual(evaluate(TARGET,[],{'corequisites':[11]})['missing_corequisite_ids'],[11])
    def test_dropped_excluded(self):self.assertEqual(evaluate(TARGET,[{**ACTIVE,'enrollment_status':'DROPPED'}],{})['current_credits'],'0')
    def test_same_offering_not_double_counted(self):self.assertEqual(evaluate(TARGET,[{**TARGET,'enrollment_status':'ENROLLED'}],{})['projected_credits'],'3.5')
    def test_duplicate_history(self):
        with self.assertRaises(BusinessRuleError):evaluate(TARGET,[ACTIVE,ACTIVE],{})
    def test_bound(self):
        with self.assertRaises(BusinessRuleError):evaluate(TARGET,[ACTIVE]*201,{})
    def test_invalid_config(self):
        for raw in ({'credit_limit':'NaN'},{'credit_limit':True},{'prevent_clash':1},{'corequisites':[True]},{'prerequisites':{'1':'0'}},{'corequisites':[1,1]},{'other':1}):
            with self.subTest(raw=raw),self.assertRaises(ValidationError):normalize_policy(raw)
    def test_config_default(self):self.assertEqual(policy_for(parse_config('{}'),TARGET),{})
    def test_config_course(self):
        c=parse_config('{"2":{"defaults":{"credit_limit":18},"courses":{"10":{"prerequisites":{"12":7}}}}}')
        p=policy_for(c,TARGET);self.assertEqual(p['credit_limit'],'18');self.assertEqual(p['prerequisites'],{'12':'7'})
    def test_config_reject_duplicate_and_self(self):
        for s in ('{"2":{},"2":{}}','{"2":{"courses":{"10":{"corequisites":[10]}}}}','{"2":{"defaults":{"corequisites":[10]}}}'):
            with self.assertRaises(ValidationError):parse_config(s)
    def test_preview_scoping(self):
        repo=Mock();repo.target.return_value=TARGET;repo.student.return_value=dict(student_status='ACTIVE',account_status='ACTIVE',role='STUDENT');repo.history.return_value=[ACTIVE]
        result=preview(STUDENT,3,repo,lambda t:{});repo.history.assert_called_once_with(8,TARGET);self.assertTrue(result['eligible_preview'])
        repo.reset_mock()
        with self.assertRaises(PermissionDeniedError):preview(STUDENT,3,repo,lambda t:{},admin_student_id=9)
        repo.target.assert_not_called()
    def test_preview_general_blockers(self):
        repo=Mock();repo.target.return_value={**TARGET,'window_status':'CLOSED','occupied':20};repo.student.return_value=dict(student_status='INACTIVE',account_status='ACTIVE',role='STUDENT');repo.history.return_value=[]
        r=preview(ADMIN,3,repo,lambda t:{},admin_student_id=9);self.assertEqual(set(r['blockers']),{'REGISTRATION_WINDOW_CLOSED','INSUFFICIENT_CAPACITY','INACTIVE_OR_INELIGIBLE'})

class Roster(unittest.TestCase):
    def test_parse(self):self.assertEqual(parse_roster('\ufeffstudent_id\r\n9\r\n8\r\n'),[8,9])
    def test_reject_invalid(self):
        for s in ('','id\n1','student_id\n1\n1','student_id\n=1','student_id\n1,2','student_id\n0','student_id\n2147483648','student_id\n'+ '\n'.join(map(str,range(1,52)))):
            with self.subTest(s=s),self.assertRaises(ValidationError):parse_roster(s)
    def test_preview_commit(self):
        repo=FakeRepo();p={'offering_id':3,'csv':'student_id\n8\n9'}
        previewed=roster(ADMIN,p,repo,SECRET,now=1000);self.assertEqual(repo.writes,[])
        self.assertEqual(roster(ADMIN,{**p,'confirm':True,'preview_token':previewed['preview_token']},repo,SECRET,commit=True,now=1001)['enrolled_count'],2)
    def test_unauthorized(self):
        repo=Mock()
        with self.assertRaises(PermissionDeniedError):roster(STUDENT,{},repo,SECRET)
        self.assertEqual(repo.mock_calls,[])
    def test_policy_blocks_batch(self):
        repo=FakeRepo();repo.rows[0]['registration_policy']={'policy_blockers':['CREDIT_LIMIT']}
        p=process(ADMIN,PAYLOAD,repo,SECRET,now=1000);self.assertFalse(p['can_commit']);self.assertIsNone(p['preview_token'])
    def test_policy_changes_stale_preview(self):
        repo=FakeRepo();repo.rows[0]['registration_policy']={'policy_blockers':[],'current_credits':'3'}
        p=process(ADMIN,PAYLOAD,repo,SECRET,now=1000);repo.rows[0]['registration_policy']['current_credits']='4'
        with self.assertRaises(BusinessRuleError):process(ADMIN,{**PAYLOAD,'confirm':True,'preview_token':p['preview_token']},repo,SECRET,commit=True,now=1001)
        self.assertEqual(repo.writes,[])

class Demand(unittest.TestCase):
    def test_report(self):
        r=report(ADMIN,2,lambda term:[{**ROW,'student_id':9}]);self.assertEqual(r['total_unallocated_demand'],3);self.assertNotIn('student_id',r['offerings'][0])
    def test_overcapacity(self):self.assertTrue(project([{**ROW,'occupied':11}])[0]['over_capacity'])
    def test_scope(self):
        repo=Mock()
        with self.assertRaises(PermissionDeniedError):report(STUDENT,2,repo)
        repo.assert_not_called()
    def test_bounds(self):
        with self.assertRaises(BusinessRuleError):project([ROW]*501)
    def test_duplicate(self):
        with self.assertRaises(BusinessRuleError):project([ROW,ROW])

class Contracts(unittest.TestCase):
    root=Path(__file__).resolve().parents[2]
    def test_service_wiring(self):
        s=(self.root/'academics/services.py').read_text();self.assertIn('enforce_configured(int(student_id), int(offering_id))',s)
        self.assertIn('PolicyEnrollmentBatch()', (self.root/'administration/bulk_enrollment_views.py').read_text())
    def test_no_ddl(self):self.assertIn('FOR UPDATE OF s.REGISTRATION_REVISION',(self.root/'academics/registration_repository.py').read_text())
    def test_routes(self):
        self.assertIn('StudentEligibilityView.as_view()', (self.root/'academics/urls.py').read_text())
        for view in ('AdminEligibilityView','RosterPreviewView','RosterCommitView','RegistrationDemandView'):
            self.assertIn(view+'.as_view()', (self.root/'administration/urls.py').read_text())
    def test_bound_queries(self):
        s=(self.root/'academics/registration_repository.py').read_text();self.assertIn('e.STUDENT_ID=?',s);self.assertIn('FETCH FIRST {MAX_ROSTER+1}',s)
        self.assertIn('cg.PUBLISHED_AT<=SYSTIMESTAMP',s)

if __name__=='__main__':unittest.main()
