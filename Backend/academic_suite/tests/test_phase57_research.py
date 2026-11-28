import ast
from pathlib import Path
from decimal import Decimal
import unittest
from types import SimpleNamespace
from unittest.mock import Mock
from core.exceptions import BusinessRuleError
from academic_suite.phase57_research import research_inventory

ROOT=Path(__file__).resolve().parents[3]
def project(**overrides):
    return dict(student_id=1,semester_id=2,supervisor_id=3,revision=1,title='Research',project_kind='THESIS',status='ACTIVE',total_count=3,accepted_count=1,pending_count=1,revision_count=1,overdue_count=1,next_due='2026-11-20',**{})|overrides
class ResearchInventoryTests(unittest.TestCase):
    def test_empty(self):self.assertEqual(research_inventory([],2)['totals']['projects'],0)
    def test_counts(self):
        d=research_inventory([project(),project(student_id=2,supervisor_id=4)],2)
        self.assertEqual(d['totals']['total_count'],6);self.assertEqual(d['totals']['overdue_count'],2);self.assertEqual(len(d['supervisors']),2)
    def test_ready(self):
        p=project(accepted_count=3,pending_count=0,revision_count=0,overdue_count=0,next_due=None)
        self.assertTrue(research_inventory([p],2)['projects'][0]['ready_to_complete'])
        p['status']='COMPLETED';self.assertFalse(research_inventory([p],2)['projects'][0]['ready_to_complete'])
    def test_wrong_term(self):
        with self.assertRaises(BusinessRuleError):research_inventory([project()],3)
    def test_duplicate(self):
        with self.assertRaises(BusinessRuleError):research_inventory([project(),project()],None)
    def test_bad_aggregate(self):
        for patch in ({'total_count':0},{'accepted_count':2},{'overdue_count':3},{'pending_count':True},{'pending_count':Decimal('1.1')},{'pending_count':None}):
            with self.subTest(patch=patch),self.assertRaises(BusinessRuleError):research_inventory([project(**patch)],2)
    def test_bad_date(self):
        for due in (None,'2026-02-30','20261120'):
            with self.assertRaises(BusinessRuleError):research_inventory([project(next_due=due)],2)
    def test_bad_closed(self):
        with self.assertRaises(BusinessRuleError):research_inventory([project(status='COMPLETED')],2)
    def test_bound(self):
        with self.assertRaises(BusinessRuleError):research_inventory([project()]*501,None)
    def test_decimal_projection(self):
        d=research_inventory([project(accepted_count=Decimal(1),feedback='SECRET',unrelated='SECRET')],2)
        self.assertEqual(d['projects'][0]['accepted_count'],1);self.assertNotIn('SECRET',str(d))
    def test_scope_and_query(self):
        path=ROOT/'Backend/academic_suite/phase45_repository.py';tree=ast.parse(path.read_text());fn=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='projects')
        fetch=Mock(return_value=[]);env=dict(fetch_all=fetch,t=lambda x:x,ident=int,BusinessRuleError=BusinessRuleError)
        exec(compile(ast.Module(body=[fn],type_ignores=[]),str(path),'exec'),env)
        for role,field in [('STUDENT','p.STUDENT_ID=?'),('INSTRUCTOR','p.SUPERVISOR_ID=?')]:
            env['projects'](None,SimpleNamespace(role=role,is_authenticated=True,student_id=5,instructor_id=5),2)
            sql,args=fetch.call_args.args;self.assertIn(field,sql);self.assertIn('p.SEMESTER_ID=?',sql);self.assertEqual(args,(2,5));self.assertIn('m.STUDENT_ID=p.STUDENT_ID AND m.SEMESTER_ID=p.SEMESTER_ID',sql);self.assertNotIn('FEEDBACK',sql);self.assertIn('TRUNC(SYSDATE)',sql)
        fetch.reset_mock()
        with self.assertRaises(BusinessRuleError):env['projects'](None,SimpleNamespace(role='GUEST',is_authenticated=True),2)
        fetch.assert_not_called()
    def test_view_wiring(self):
        s=(ROOT/'Backend/academic_suite/phase45_views.py').read_text();self.assertEqual(s.count('reply(research_inventory('),2);self.assertIn('r.require_enabled()',s)
