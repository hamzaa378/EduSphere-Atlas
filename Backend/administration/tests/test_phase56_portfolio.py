import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from decimal import Decimal
from administration.phase56_portfolio import project,portfolio,MAX_OFFERINGS,count
from core.exceptions import BusinessRuleError,PermissionDeniedError,ValidationError

ADMIN=SimpleNamespace(role='ADMIN',is_authenticated=True)

def row(oid=1,**kw):
    return dict(offering_id=oid,program_id=1,program_name='Computing',department_id=1,department_name='Engineering',status='OPEN',capacity=10,enrolled=4,completed=2,published=3,legacy_waitlisted=1) | kw

class PortfolioTests(unittest.TestCase):
    def test_denied_before_query(self):
        repo=Mock()
        for role,auth in [('STUDENT',True),('INSTRUCTOR',True),('ADMIN',False)]:
            with self.assertRaises(PermissionDeniedError):portfolio(SimpleNamespace(role=role,is_authenticated=auth),1,repo)
        repo.assert_not_called()
    def test_bad_term(self):
        repo=Mock()
        for v in [True,0,-1,'1']:
            with self.assertRaises(ValidationError):portfolio(ADMIN,v,repo)
        repo.assert_not_called()
    def test_term_scope(self):
        repo=Mock(return_value=([row()],{}));self.assertEqual(portfolio(ADMIN,7,repo)['semester_id'],7);repo.assert_called_once_with(7)
    def test_totals(self):
        x=project(1,[row(),row(2,program_id=2,program_name='Math',status='CLOSED',published=6)],{})
        self.assertEqual(x['totals']['eligible_grade_records'],12);self.assertEqual(x['totals']['publication_pct'],75);self.assertEqual(x['totals']['open_capacity'],10);self.assertEqual(x['totals']['open_occupied'],6);self.assertEqual(len(x['programs']),2);self.assertEqual(len(x['departments']),1)
    def test_group_weighted_not_average(self):
        x=project(1,[row(enrolled=1,completed=0,published=1),row(2,enrolled=9,completed=0,published=0)],{})
        self.assertEqual(x['departments'][0]['publication_pct'],10)
    def test_empty(self):
        x=project(1,[],{});self.assertIsNone(x['totals']['publication_pct']);self.assertEqual(x['departments'],[]);self.assertIsNone(x['extensions']['holds']['counts'])
    def test_over_capacity_completed(self):self.assertEqual(project(1,[row(capacity=5)],{})['totals']['open_over_capacity'],1)
    def test_duplicate(self):
        with self.assertRaises(BusinessRuleError):project(1,[row(),row()],{})
    def test_bad_counts(self):
        for v in [True,None,-1,1.3,'NaN','Infinity']:
            with self.assertRaises(BusinessRuleError):count(v)
        self.assertEqual(count(Decimal('2.0')),2)
    def test_bad_grade_count(self):
        with self.assertRaises(BusinessRuleError):project(1,[row(published=7)],{})
    def test_bad_label(self):
        with self.assertRaises(BusinessRuleError):project(1,[row(),row(2,program_name='Other')],{})
    def test_unknown_status(self):
        with self.assertRaises(BusinessRuleError):project(1,[row(status='UNKNOWN')],{})
    def test_bound(self):
        with self.assertRaises(BusinessRuleError):project(1,[row(i) for i in range(MAX_OFFERINGS+1)],{})
    def test_extensions(self):
        x=project(1,[row()],{'registration':{'queue_tickets':2},'academic':dict(saved_course_plans=1,current_course_plans=0,active_projects=2,completed_projects=1,past_due_milestones=1),'holds':{'active_holds':0}})
        self.assertEqual(x['extensions']['registration']['counts']['queue_tickets'],2);self.assertEqual(x['extensions']['holds']['status'],'AVAILABLE')
    def test_bad_extensions(self):
        for ex in [{'holds':{}},{'academic':dict(saved_course_plans=2,current_course_plans=0,active_projects=0,completed_projects=0,past_due_milestones=0)}]:
            with self.assertRaises(BusinessRuleError):project(1,[row()],ex)
    def test_projection_no_personal_fields(self):
        x=project(1,[row(student_name='PRIVATE',student_id=99,grade_code='A')],{})
        self.assertNotIn('PRIVATE',str(x));self.assertNotIn('student_id',str(x));self.assertNotIn('grade_code',str(x))
    def test_source_contract(self):
        root=Path(__file__).resolve().parents[1];s=(root/'phase56_repository.py').read_text();v=(root/'phase56_views.py').read_text()
        self.assertIn('WHERE ec.SEMESTER_ID=?',s);self.assertIn('(term,term)',s);self.assertIn('PUBLISHED_AT<=SYSTIMESTAMP',s);self.assertIn('FETCH FIRST 1001 ROWS ONLY',s);self.assertNotIn('UPDATE ',s);self.assertIn('permission_classes=[IsAdmin]',v);self.assertIn('no-store, private',v)
