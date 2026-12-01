"""Portable service tests; simulated lock ordering, not native Oracle concurrency."""
import ast
import contextlib
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import Mock, patch
from core.constants import Roles, ActivityTypes
from core.exceptions import ValidationError, BusinessRuleError, PermissionDeniedError, NotFoundError
from core.validators import validate_positive_integer
from quiz.grading_revision import grading_revision, require_grading_revision, validate_release_snapshot

SOURCE = Path(__file__).resolve().parents[1] / 'quiz/services.py'
TREE = ast.parse(SOURCE.read_text(encoding='utf-8'))
CLASS = next(n for n in TREE.body if isinstance(n, ast.ClassDef) and n.name == 'QuizService')


def load(name, env):
    node = next(n for n in CLASS.body if isinstance(n, ast.FunctionDef) and n.name == name)
    # Compile a fresh copy so decorator inspection remains meaningful.
    import copy
    node = copy.deepcopy(node)
    node.decorator_list = []
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(SOURCE), 'exec'), env)
    return env[name]


class QuizWriteTests(unittest.TestCase):
    def setUp(self):
        self.events = []
        self.attempt = {'attempt_id': 11, 'quiz_id': 4, 'student_id': 3, 'submitted_at': None}
        self.response = {'response_id': 8, 'attempt_id': 11, 'student_id': 3, 'question_id': 9, 'submitted_at': None}
        self.question = {'question_type': 'MCQ_SINGLE'}
        def role(actual, allowed):
            if actual not in allowed:
                raise PermissionDeniedError('role')
        @contextlib.contextmanager
        def tx():
            self.events.append('begin')
            try:
                yield
            except Exception:
                self.events.append('rollback'); raise
            else:
                self.events.append('commit')
        self.env = dict(Roles=Roles, ActivityTypes=ActivityTypes, require_role=role,
                        validate_positive_integer=validate_positive_integer, ValidationError=ValidationError,
                        BusinessRuleError=BusinessRuleError, NotFoundError=NotFoundError,
                        PermissionDeniedError=PermissionDeniedError, oracle_transaction=tx,
                        get_attempt=Mock(return_value=dict(self.attempt)),
                        lock_attempt_for_answer_update=Mock(side_effect=lambda *_: self.events.append('lock') or self.attempt),
                        get_attempt_submission_state=Mock(side_effect=lambda *_: self.events.append('state') or {'submission_state':'READY'}),
                        submit_quiz_attempt=Mock(side_effect=lambda *_: self.events.append('submit')),
                        auto_grade_attempt=Mock(side_effect=lambda *_: self.events.append('grade') or {'final_marks':7}),
                        log_activity=Mock(side_effect=lambda **_: self.events.append('audit')),
                        get_response=Mock(return_value=self.response), get_question=Mock(return_value=self.question),
                        get_option=Mock(return_value={'question_id':9}), get_quiz=Mock(return_value={'question_draw_count':None}),
                        question_belongs_to_quiz=Mock(return_value=True), get_selected_options=Mock(return_value=[]),
                        read_attempt_variant_snapshot=Mock(return_value={'variant_snapshot':'snapshot'}),
                        read_selected_question_ids=Mock(return_value=[10]),
                        add_response_option=Mock(side_effect=lambda *_: self.events.append('option')),
                        get_question_options=Mock(return_value=[{'option_id':1},{'option_id':2}]),
                        get_response_by_attempt_question=Mock(return_value=None),
                        create_response=Mock(return_value=self.response), replace_response_text=Mock(), clear_response_children=Mock())
    def submit(self):
        return load('submit_attempt', self.env)(2,3,Roles.STUDENT,11)
    def append(self):
        # Preserve repository function because extracted service has same name.
        repo = self.env['add_response_option']
        fn = load('add_response_option', self.env)
        self.env['add_response_option'] = repo
        return fn(3,Roles.STUDENT,8,1)
    def save(self, options):
        return load('submit_response', self.env)(2,3,Roles.STUDENT,11,9,None,selected_option_ids=options)
    def test_finalization_commit_precedes_judge(self):
        result = self.submit()
        self.assertEqual(self.events,['begin','lock','state','submit','audit','commit','grade'])
        self.assertEqual(result['grading'],{'status':'PROCESSED'})
    def test_expired_and_closed_finalize(self):
        for state in ('DURATION_EXPIRED','QUIZ_CLOSED'):
            self.env['get_attempt_submission_state'].side_effect=None
            self.env['get_attempt_submission_state'].return_value={'submission_state':state}
            self.assertEqual(self.submit()['grading']['status'],'PROCESSED')
    def test_concurrent_submission_rejected(self):
        self.attempt['submitted_at']='now'
        with self.assertRaises(BusinessRuleError): self.submit()
        self.env['submit_quiz_attempt'].assert_not_called(); self.env['auto_grade_attempt'].assert_not_called()
        self.assertEqual(self.events[-1],'rollback')
    def test_unauthorized_does_not_lock(self):
        self.env['get_attempt'].return_value={'student_id':4}
        with self.assertRaises(PermissionDeniedError): self.submit()
        self.env['lock_attempt_for_answer_update'].assert_not_called()
    def test_post_lock_owner_rechecked(self):
        self.attempt['student_id']=4
        with self.assertRaises(PermissionDeniedError): self.submit()
        self.env['submit_quiz_attempt'].assert_not_called()
    def test_unknown_state_fails_closed(self):
        self.env['get_attempt_submission_state'].side_effect=None
        self.env['get_attempt_submission_state'].return_value={'submission_state':'UNKNOWN'}
        with self.assertRaises(BusinessRuleError): self.submit()
        self.env['submit_quiz_attempt'].assert_not_called()
    def test_audit_failure_rolls_back_before_judge(self):
        self.env['log_activity'].side_effect=RuntimeError('write failed')
        with self.assertRaises(RuntimeError): self.submit()
        self.assertEqual(self.events[-1],'rollback'); self.env['auto_grade_attempt'].assert_not_called()
    def test_judge_failure_keeps_submission(self):
        self.env['auto_grade_attempt'].side_effect=RuntimeError('private error')
        self.assertEqual(self.submit()['grading'],{'status':'RETRY_REQUIRED'})
        self.assertEqual(self.events[-1],'commit')
    def test_legacy_append_locks_and_rereads(self):
        self.append(); self.assertEqual(self.events,['lock','state','option'])
        self.assertEqual(self.env['get_response'].call_count,2)
        node=next(n for n in CLASS.body if isinstance(n,ast.FunctionDef) and n.name=='add_response_option')
        self.assertTrue(any(isinstance(n,ast.Name) and n.id=='atomic_oracle' for n in node.decorator_list))
    def test_legacy_append_rejects_finalized(self):
        self.attempt['submitted_at']='now'
        with self.assertRaises(BusinessRuleError): self.append()
        self.env['add_response_option'].assert_not_called()
    def test_legacy_append_rejects_expired(self):
        self.env['get_attempt_submission_state'].side_effect=None
        self.env['get_attempt_submission_state'].return_value={'submission_state':'DURATION_EXPIRED'}
        with self.assertRaises(BusinessRuleError): self.append()
        self.env['add_response_option'].assert_not_called()
    def test_legacy_append_rejects_response_changed_while_waiting(self):
        self.env['get_response'].side_effect=[self.response,None]
        with self.assertRaises(NotFoundError): self.append()
        self.env['add_response_option'].assert_not_called()
    def test_legacy_append_rejects_cross_owner_before_lock(self):
        self.response['student_id']=4
        with self.assertRaises(PermissionDeniedError): self.append()
        self.env['lock_attempt_for_answer_update'].assert_not_called()
    def test_legacy_append_rejects_nonchoice(self):
        self.question['question_type']='MATCHING'
        with self.assertRaises(ValidationError): self.append()
        self.env['add_response_option'].assert_not_called()
    def test_legacy_append_rejects_unselected_pool_question(self):
        self.env['get_quiz'].return_value={'question_draw_count':1}
        with self.assertRaises(PermissionDeniedError): self.append()
        self.env['add_response_option'].assert_not_called()
    def test_legacy_append_rejects_cross_question(self):
        self.env['get_option'].return_value={'question_id':10}
        with self.assertRaises(ValidationError): self.append()
        self.env['add_response_option'].assert_not_called()
    def test_duplicate_append_is_idempotent_while_open(self):
        self.env['get_selected_options'].return_value=[{'option_id':1}]
        self.append(); self.env['add_response_option'].assert_not_called()
    def test_single_choice_cannot_append_second(self):
        self.env['get_selected_options'].return_value=[{'option_id':2}]
        with self.assertRaises(ValidationError): self.append()
        self.env['add_response_option'].assert_not_called()
    def test_multi_choice_can_append_second(self):
        self.question['question_type']='MCQ_MULTI'
        self.env['get_selected_options'].return_value=[{'option_id':2}]
        self.append(); self.env['add_response_option'].assert_called_once_with(8,1)
    def test_replacement_rejects_lossy_ids(self):
        for invalid in (True,1.9,float('inf'),float('nan'),'1.0','1_0'):
            with self.subTest(invalid=invalid), self.assertRaises(ValidationError): self.save([invalid])
        self.env['create_response'].assert_not_called()
    def test_replacement_rejects_oversize_selection(self):
        with self.assertRaises(ValidationError): self.save([1,2,1])
        self.env['create_response'].assert_not_called()
    def test_replacement_foreign_attempt_never_locks(self):
        self.env['get_attempt'].return_value={'student_id':4}
        with self.assertRaises(PermissionDeniedError): self.save([1])
        self.env['lock_attempt_for_answer_update'].assert_not_called()
    def test_replacement_rechecks_after_wait(self):
        self.attempt['submitted_at']='now'
        with self.assertRaises(BusinessRuleError): self.save([1])
        self.env['create_response'].assert_not_called()
    def test_replacement_valid_choice(self):
        self.save(['1']); self.env['add_response_option'].assert_called_once_with(8,1)


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.grading={'grading_id':5,'quiz_id':4,'grading_status':'REVIEWED','final_marks':4,'max_marks':5,'component_id':7}
        self.grades=[{'question_id':1,'marks_awarded':4,'max_marks':5}]
        self.env=dict(__package__='quiz', Roles=Roles, require_role=lambda *_:None,
            PermissionDeniedError=PermissionDeniedError, NotFoundError=NotFoundError,
            BusinessRuleError=BusinessRuleError, get_grading_for_attempt=Mock(return_value=self.grading),
            get_quiz_context=Mock(return_value={'offering_id':7}), instructor_owns_offering=Mock(return_value=True),
            get_enrollment_context_for_quiz_attempt=Mock(return_value={'enrollment_id':20}),
            release_grading=Mock(return_value=1), get_question_grades=Mock(return_value=self.grades),
            require_grading_revision=require_grading_revision,validate_release_snapshot=validate_release_snapshot)
        self.lock=Mock(); self.fake=types.ModuleType('quiz.auto_grader'); self.fake.lock_quiz_enrollment=self.lock
    def release(self):
        repo=self.env['release_grading']; fn=load('release_grading',self.env); self.env['release_grading']=repo
        with patch.dict(sys.modules,{'quiz.auto_grader':self.fake}): return fn(2,3,Roles.INSTRUCTOR,11,expected_revision=grading_revision(self.grading,self.grades))
    def test_release_serialized(self):
        self.release(); self.lock.assert_called_once_with(20); self.env['get_grading_for_attempt'].assert_called_with(11)
        self.assertEqual(self.env['get_grading_for_attempt'].call_count,2)
        self.env['release_grading'].assert_called_once_with(5)
        node=next(n for n in CLASS.body if isinstance(n,ast.FunctionDef) and n.name=='release_grading')
        self.assertTrue(any(isinstance(n,ast.Name) and n.id=='atomic_oracle' for n in node.decorator_list))
    def test_release_rechecks_state_after_lock(self):
        self.env['get_grading_for_attempt'].side_effect=[self.grading,dict(self.grading,grading_status='RELEASED')]
        with self.assertRaises(BusinessRuleError): self.release()
        self.env['release_grading'].assert_not_called()
    def test_release_rechecks_permission(self):
        self.env['instructor_owns_offering'].side_effect=[True,False]
        with self.assertRaises(PermissionDeniedError): self.release()
        self.env['release_grading'].assert_not_called()
    def test_review_rechecks_permission(self):
        self.env['instructor_owns_offering'].side_effect=[True,False]
        fn=load('review_grading',self.env)
        with patch.dict(sys.modules,{'quiz.auto_grader':self.fake}), self.assertRaises(PermissionDeniedError): fn(2,3,Roles.INSTRUCTOR,11)
        self.env['get_question_grades'].assert_not_called()
    def test_release_requires_enrollment(self):
        self.env['get_enrollment_context_for_quiz_attempt'].return_value=None
        with self.assertRaises(BusinessRuleError): self.release()
        self.lock.assert_not_called()
