import unittest
from types import SimpleNamespace as U
from academic_suite.phase60_progress import policy_preview
from academic_suite.phase67_evidence import portfolio
from core.exceptions import BusinessRuleError,NotFoundError,ValidationError
from test_phase67_evidence import Repo,S,I,A
from test_phase60_progress import row

class Curriculum(unittest.TestCase):
    def evaluate(self,rows,ids=[1],codes=['C1'],mode='HIGHEST_GRADE'):
        return policy_preview({'records':rows},dict(repeat_policy=mode,pass_point='3',target_credits='3',required_courses=codes),required_ids=ids)
    def test_wrong_course_same_code(self):
        r=self.evaluate([row(1,2,1,code='C1')]);self.assertFalse(r['scenario_targets_met']);self.assertFalse(r['required_courses'][0]['qualifying_published_completion'])
    def test_renamed_course(self):
        r=self.evaluate([row(1,1,1,code='RENAMED')]);self.assertTrue(r['scenario_targets_met']);self.assertEqual(r['required_courses'][0]['course_id'],1)
    def test_duplicate_display_codes(self):
        r=self.evaluate([row(1,1,1,code='X'),row(2,2,2,code='X')],[1,2],['X','X']);self.assertTrue(r['scenario_targets_met'])
    def test_selected_term_contribution(self):
        r=self.evaluate([row(1,1,1,'2'),row(2,1,2,'5'),row(3,2,1,'4')]);self.assertEqual([(v['semester_id'],v['weighted_mean'],v['selected_credits']) for v in r['selected_term_contributions']],[(1,'4.00','3'),(2,'5.00','3')]);self.assertFalse(r['official'])
    def test_blocked_no_contributions(self):
        r=self.evaluate([row(1,1,1),row(2,1,1)]);self.assertEqual(r['selected_term_contributions'],[])
    def test_invalid_mapping(self):
        for ids in ([True],[1,2],[0]):
            with self.assertRaises(ValidationError):self.evaluate([],ids)
    def test_legacy_code_matching(self):
        p=dict(repeat_policy='REVIEW',pass_point='3',target_credits='3',required_courses=['C1']);self.assertTrue(policy_preview({'records':[row(1,2,1,code='C1')]},p)['scenario_targets_met'])

class EvidencePortfolio(unittest.TestCase):
    def setUp(self):
        self.r=Repo();self.r.p['title']='Thesis';self.r.ms[0].update(title='Methods',due_date='2026-12-01',feedback=None)
        self.r.rows=[dict(version_no=1.,body='First version',status='REVISION_REQUIRED',feedback='Revise',submitted_at='now',reviewed_at='then',private_extra='hidden'),dict(version_no=2.,body='Second version',status='SUBMITTED',feedback=None,submitted_at='now',reviewed_at=None)]
    def test_export_history(self):
        d=portfolio(S,5,2,self.r);self.assertEqual(d['milestones'][0]['evidence'][1]['body'],'Second version');self.assertEqual(d['milestones'][0]['status'],'PENDING');self.assertNotIn('private_extra',str(d));self.assertFalse(d['official']);self.assertFalse(self.r.logs)
    def test_staff(self):
        self.assertEqual(portfolio(I,5,2,self.r),portfolio(A,5,2,self.r))
    def test_foreign(self):
        for u in (U(role='STUDENT',student_id=6,is_authenticated=True),U(role='INSTRUCTOR',instructor_id=8,is_authenticated=True),U(role='ADMIN',is_authenticated=False)):
            with self.assertRaises(NotFoundError):portfolio(u,5,2,self.r)
    def test_reassignment(self):
        self.r.p['supervisor_id']=8
        with self.assertRaises(NotFoundError):portfolio(I,5,2,self.r)
    def test_bad_history(self):
        self.r.rows[-1]['version_no']=4
        with self.assertRaises(BusinessRuleError):portfolio(S,5,2,self.r)
    def test_duplicate_milestone(self):
        self.r.ms*=2
        with self.assertRaises(BusinessRuleError):portfolio(A,5,2,self.r)
    def test_limit(self):
        self.r.ms*=31
        with self.assertRaises(BusinessRuleError):portfolio(A,5,2,self.r)
