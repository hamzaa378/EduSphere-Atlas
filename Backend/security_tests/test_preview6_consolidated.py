"""Portable validation and transactional feedback contract tests."""
import ast
import contextlib
from decimal import Decimal, InvalidOperation
from pathlib import Path
import unittest
from unittest.mock import Mock
from core.validators import validate_positive_integer
from assignments.review_revision import review_revision, require_review_revisions, resulting_revisions
from core.exceptions import ValidationError, NotFoundError, PermissionDeniedError
ROOT = Path(__file__).resolve().parents[1]

class InputTests(unittest.TestCase):
    def test_integral_values(self):
        for value in (1, 2.0, Decimal('3.00'), '4', ' 005 '):
            self.assertTrue(validate_positive_integer(value, 'id'))
    def test_lossy_values(self):
        for value in (True, False, 1.9, Decimal('2.1'), float('nan'), float('inf'), Decimal('sNaN')):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                validate_positive_integer(value, 'id')
    def test_invalid_strings_and_bounds(self):
        for value in ('1.0', '1e2', '1_0', '²', '', '9'*39, 0, -1, 10**38, None, []):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                validate_positive_integer(value, 'id')

class FeedbackTests(unittest.TestCase):
    def setUp(self):
        self.events = []
        @contextlib.contextmanager
        def transaction():
            self.events.append('begin')
            try:
                yield
            except Exception:
                self.events.append('rollback'); raise
            else:
                self.events.append('commit')
        self.snapshot={'submission_id':2,'assignment_id':1,'feedback':'Old'}
        self.assignment = {'offering_id':3,'component_id':None,'practice_max_marks':10,'has_rubric':'N'}
        self.env = dict(validate_positive_integer=validate_positive_integer, ValidationError=ValidationError,
            NotFoundError=NotFoundError, PermissionDeniedError=PermissionDeniedError,
            Decimal=Decimal, InvalidOperation=InvalidOperation, oracle_transaction=transaction,
            lock_assignment_for_submission=Mock(side_effect=lambda *_: self.events.append('lock') or {'assignment_id':1}),
            get_assignment=Mock(side_effect=lambda *_: self.events.append('read') or self.assignment),
            instructor_owns_offering=Mock(side_effect=lambda *_: self.events.append('authorize') or True),
            get_assignment_submissions=Mock(return_value=[self.snapshot]),
            require_review_revisions=require_review_revisions,resulting_revisions=resulting_revisions,
            record_submission_feedback=Mock(side_effect=lambda *a,**kw: self.events.append('write') or 1))
        source = ROOT/'assignments/services.py'
        tree=ast.parse(source.read_text())
        cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='AssignmentService')
        fn=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='give_feedback')
        fn.decorator_list=[]
        exec(compile(ast.Module(body=[fn],type_ignores=[]),str(source),'exec'),self.env)
    def run_feedback(self, marks=8, set_marks=True):
        return self.env['give_feedback'](9,1,2,'Good',marks,set_marks,review_revision(self.snapshot))
    def test_lock_before_read_and_write(self):
        self.run_feedback()
        self.assertEqual(self.events,['read','authorize','begin','lock','read','authorize','write','commit'])
    def test_missing_assignment_rollback(self):
        self.env['lock_assignment_for_submission'].side_effect=None
        self.env['lock_assignment_for_submission'].return_value=None
        with self.assertRaises(NotFoundError): self.run_feedback()
        self.env['get_assignment'].assert_called_once_with(1)
        self.env['record_submission_feedback'].assert_not_called()
        self.assertEqual(self.events[-1],'rollback')
    def test_recheck_authorization(self):
        self.env['instructor_owns_offering'].side_effect=[True,False]
        with self.assertRaises(PermissionDeniedError): self.run_feedback()
        self.env['record_submission_feedback'].assert_not_called()
    def test_rubric_scores_blocked_but_feedback_allowed(self):
        self.assignment['has_rubric']='Y'
        with self.assertRaises(ValidationError): self.run_feedback()
        self.env['record_submission_feedback'].assert_not_called()
        self.run_feedback(None,False)
        self.assertFalse(self.env['record_submission_feedback'].call_args.kwargs['set_marks'])
    def test_official_marks_blocked(self):
        self.assignment['component_id']=7
        with self.assertRaises(ValidationError): self.run_feedback()
        self.env['record_submission_feedback'].assert_not_called()
    def test_zero_updated_rows_rollback(self):
        self.env['record_submission_feedback'].side_effect=None
        self.env['record_submission_feedback'].return_value=0
        with self.assertRaises(NotFoundError): self.run_feedback()
        self.assertEqual(self.events[-1],'rollback')
    def test_database_write_predicate(self):
        source=ROOT/'assignments/repository.py'; tree=ast.parse(source.read_text())
        fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='record_submission_feedback')
        execute=Mock(return_value=1); env={'execute':execute,'object_name':lambda n:n}
        exec(compile(ast.Module(body=[fn],type_ignores=[]),str(source),'exec'),env)
        env['record_submission_feedback'](1,2,'Review',3,True)
        sql,args=execute.call_args.args
        self.assertIn('a.COMPONENT_ID IS NULL',sql); self.assertIn('a.RUBRIC_CONFIG IS NULL',sql)
        self.assertNotIn('STUDENT_MARK',sql); self.assertEqual(args,('Review',3,2,1,1))
