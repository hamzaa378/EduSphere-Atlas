"""Offline behavioral contract for student answer-key isolation.

No Oracle/Django dependencies: execute only the real service methods extracted
from the source AST against strict fake repositories. This tests the returned
student payload rather than relying on browser hiding or source string checks.
Run: python -m unittest quiz.tests.test_answer_key_security -v
"""
import ast
import copy
import json
from pathlib import Path
import types
import unittest
from unittest.mock import Mock

SOURCE = Path(__file__).resolve().parents[1] / 'services.py'


class ValidationError(Exception):
    pass


class PermissionDeniedError(Exception):
    pass


class NotFoundError(Exception):
    pass


class BusinessRuleError(Exception):
    pass


class Roles:
    STUDENT = 'STUDENT'
    INSTRUCTOR = 'INSTRUCTOR'
    ADMIN = 'ADMIN'


def require_role(role, allowed):
    if role not in allowed:
        raise PermissionDeniedError('Forbidden')


def validate_positive_integer(value, name):
    if int(value) <= 0:
        raise ValidationError(name)


def method(name, env):
    """Compile a real QuizService static method with its decorators stripped."""
    tree = ast.parse(SOURCE.read_text('utf-8'))
    klass = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'QuizService')
    func = copy.deepcopy(next(n for n in klass.body if isinstance(n, ast.FunctionDef) and n.name == name))
    func.decorator_list = []
    module = ast.fix_missing_locations(ast.Module(body=[func], type_ignores=[]))
    exec(compile(module, str(SOURCE), 'exec'), env)
    return env[name]


def common():
    return {
        'Roles': Roles,
        'require_role': require_role,
        'validate_positive_integer': validate_positive_integer,
        'PermissionDeniedError': PermissionDeniedError,
        'NotFoundError': NotFoundError,
        'BusinessRuleError': BusinessRuleError,
        'ValidationError': ValidationError,
    }


class StudentReviewSecurityTest(unittest.TestCase):
    def setUp(self):
        self.context = {
            'student_id': 3, 'submitted_at': '2026-11-03T11:00',
            'allow_mark_view': 'Y', 'allow_answer_review': 'Y',
            'review_allowed': 1, 'grading_status': 'RELEASED',
            'long_text_count': 0, 'attempt_id': 32, 'attempt_no': 3,
            'quiz_id': 165, 'quiz_title': 'Practice test',
        }
        questions = [
            {'question_id': n, 'question_order': n, 'question_marks': 5,
             'question_text': f'Question {n}', 'question_type': kind,
             'response_id': 100+n, 'response_text': 'MY_OWN_ANSWER'}
            for n, kind in enumerate((
                'MCQ_SINGLE', 'MCQ_MULTI', 'TRUE_FALSE', 'ORDERING',
                'MATCHING', 'NUMERICAL', 'SHORT_TEXT', 'FILL_BLANK',
                'LONG_TEXT', 'CODING'), 1)
        ]
        self.poison = Mock(side_effect=AssertionError('Student review accessed answer-key source'))
        self.env = common() | {
            'get_attempt_result_context': lambda _id: self.context,
            'get_attempt_review_questions': lambda _id: questions,
            'read_attempt_variant_snapshot': lambda _id: {'variant_snapshot':None},
            'parse_snapshot': lambda raw: None,
            'get_selected_options': lambda _id: [
                {'option_id': 21, 'option_text': 'MY_SELECTED_OPTION',
                 'option_order': 1, 'is_correct': 'N', 'match_key': 'SECRET_MATCH_KEY'}],
            'get_response_order_items': lambda _id: [
                {'position_order': 2, 'option_text': 'MY_SECOND_ITEM',
                 'option_order': 99, 'is_correct': 'Y'}],
            'get_response_match_items': lambda _id: [
                {'left_option_text': 'MY_LEFT', 'right_option_text': 'MY_RIGHT',
                 'match_key': 'SECRET_MATCH_KEY'}],
            'get_question_options': self.poison,
            'get_numeric_rule': self.poison,
            'get_keywords': self.poison,
            'get_question_grades': self.poison,
            'get_grading_for_attempt': self.poison,
        }
        self.review = method('attempt_review', self.env)

    def test_no_answer_keys_for_any_question_type(self):
        result = self.review(student_id=3, user_role=Roles.STUDENT, attempt_id=32)
        self.assertEqual(len(result['questions']), 10)
        text = json.dumps(result)
        for secret in ('SECRET_MATCH_KEY', 'correct_answer', 'expected_output',
                       'is_correct', 'option_order', 'coding_config', 'keyword_text',
                       'grading_note', 'marks_awarded', 'expected_value'):
            self.assertNotIn(secret, text)
        self.assertIn('MY_SELECTED_OPTION', text)
        self.assertIn('MY_SECOND_ITEM', text)
        self.assertIn('MY_OWN_ANSWER', text)
        self.poison.assert_not_called()

    def test_student_cannot_read_other_students_review(self):
        with self.assertRaises(PermissionDeniedError):
            self.review(student_id=4, user_role=Roles.STUDENT, attempt_id=32)

    def test_student_cannot_review_active_attempt(self):
        self.context['submitted_at'] = None
        with self.assertRaises(BusinessRuleError):
            self.review(student_id=3, user_role=Roles.STUDENT, attempt_id=32)

    def test_student_review_respects_instructor_controls(self):
        self.context['allow_answer_review'] = 'N'
        with self.assertRaises(PermissionDeniedError):
            self.review(student_id=3, user_role=Roles.STUDENT, attempt_id=32)
        self.context['allow_answer_review'] = 'Y'
        self.context['allow_mark_view'] = 'N'
        with self.assertRaises(PermissionDeniedError):
            self.review(student_id=3, user_role=Roles.STUDENT, attempt_id=32)


class StudentContentSecurityTest(unittest.TestCase):
    def setUp(self):
        self.state = {'submission_state': 'READY'}
        self.quiz = {
            'quiz_id': 165, 'quiz_title': 'Practice test', 'offering_id': 3,
            'close_at': None, 'duration_minutes': 20, 'component_id': None,
            'coding_config': 'SECRET_FULL_CODING_TESTS',
            'answer_key': 'SECRET_FULL_ANSWER_KEY',
        }
        self.attempt = {'attempt_id': 32, 'student_id': 3, 'started_at': '2026-11-03T10:00'}
        self.get_rows = Mock(return_value=[
            {'question_id': 7, 'question_order': 1, 'question_marks': 5,
             'question_text': 'Select the answer', 'question_type': 'MCQ_SINGLE',
             'option_id': 100, 'option_text': 'Alpha', 'option_order': 1, 'is_correct': 'Y'},
            {'question_id': 7, 'question_order': 1, 'question_marks': 5,
             'question_text': 'Select the answer', 'question_type': 'MCQ_SINGLE',
             'option_id': 101, 'option_text': 'Beta', 'option_order': 2, 'is_correct': 'N'},
        ])
        self.shuffle = Mock(side_effect=lambda opts, *a: list(reversed(opts)))
        self.env = common() | {
            'get_quiz_context': lambda _qid: self.quiz,
            'get_open_attempt_for_student_quiz': lambda *_: self.attempt,
            'get_attempt_submission_state': lambda *_: self.state,
            'get_quiz_content_rows': self.get_rows,
            'read_attempt_variant_snapshot': lambda _id: {'variant_snapshot':None},
            'parse_snapshot': lambda raw: None,
            'get_quiz_variant_source': lambda _id: [],
            'require_snapshot': lambda ids,snapshot: None,
            'get_student_coding_metadata': lambda _: {},
            'get_keywords': Mock(side_effect=AssertionError('not expected for MCQ')),
            'load_responses': lambda _: {},
            '_student_option_shuffle': self.shuffle,
        }
        self.content = method('quiz_content', self.env)

    def test_student_question_payload_excludes_keys_and_future_columns(self):
        result = self.content(Roles.STUDENT, 3, None, 165)
        value = json.dumps(result)
        self.assertIn('Alpha', value)
        self.assertNotIn('SECRET_FULL_CODING_TESTS', value)
        self.assertNotIn('SECRET_FULL_ANSWER_KEY', value)
        self.assertNotIn('is_correct', value)
        self.assertNotIn('option_order', value)
        self.assertNotIn('match_key', value)
        self.assertEqual(result['questions'][0]['options'][0]['option_text'], 'Beta')
        self.shuffle.assert_called_once()
        self.assertEqual(self.get_rows.call_args.kwargs['include_correct'], False)

    def test_expired_attempt_cannot_fetch_questions(self):
        for state in ('QUIZ_CLOSED', 'DURATION_EXPIRED', 'ALREADY_SUBMITTED'):
            with self.subTest(state=state):
                self.state['submission_state'] = state
                self.get_rows.reset_mock()
                with self.assertRaises(BusinessRuleError):
                    self.content(Roles.STUDENT, 3, None, 165)
                self.get_rows.assert_not_called()

    def test_instructor_only_question_detail_is_not_accessible(self):
        no_student = method('question_detail', common() | {'validate_positive_integer': validate_positive_integer})
        with self.assertRaises(PermissionDeniedError):
            no_student(Roles.STUDENT, 7, instructor_id=None, user_id=3)


class RetakeScorePrivacyTest(unittest.TestCase):
    def test_marks_cannot_be_used_as_oracle_before_attempts_finished(self):
        result = {
            'student_id': 3, 'submitted_at': '2026-11-03',
            'allow_mark_view': 'Y', 'review_allowed': 0,
            'grading_status': 'AUTO_GRADED', 'long_text_count': 0,
            'attempt_id': 32, 'attempt_no': 1, 'quiz_id': 165,
            'quiz_title': 'Practice', 'component_id': None,
            'component_name': None, 'offering_id': 3,
            'max_marks': 10, 'grading_id': 7, 'final_marks': 10,
            'graded_at': '2026-11-03',
        }
        f = method('attempt_result', common() | {
            'get_attempt_result_context': lambda _id: result,
        })
        with self.assertRaises(PermissionDeniedError):
            f(3, Roles.STUDENT, 32)
        result['review_allowed'] = 1
        self.assertEqual(f(3, Roles.STUDENT, 32)['marks_obtained'], 10)

    def test_all_retakes_must_be_submitted_before_mark_release(self):
        repo = (SOURCE.parent / 'repository.py').read_text('utf-8')
        self.assertEqual(repo.count('AND qa2.SUBMITTED_AT IS NOT NULL'), 2)
        self.assertIn('bool(row.get("review_allowed"))', SOURCE.read_text('utf-8'))


class QuizEndpointResponseSecurityTest(unittest.TestCase):
    def test_every_quiz_api_view_uses_no_store_response(self):
        views = (SOURCE.parent / 'views.py').read_text('utf-8')
        tree = ast.parse(views)
        classes = [n for n in tree.body if isinstance(n, ast.ClassDef)]
        view_classes = [n for n in classes if n.name.endswith('View') and n.name != 'NoStoreQuizAPIView']
        self.assertGreater(len(view_classes), 20)
        base = next(n for n in classes if n.name == 'NoStoreQuizAPIView')
        self.assertEqual(base.bases[0].id, 'APIView')
        for cls in view_classes:
            with self.subTest(view=cls.name):
                self.assertEqual(len(cls.bases), 1)
                self.assertIsInstance(cls.bases[0], ast.Name)
                self.assertEqual(cls.bases[0].id, 'NoStoreQuizAPIView')
        self.assertIn("response['Cache-Control'] = 'private, no-store, max-age=0'", views)
        self.assertIn("response['Pragma'] = 'no-cache'", views)

    def test_student_cannot_query_instructor_question_and_grading_views(self):
        views = (SOURCE.parent / 'views.py').read_text('utf-8')
        tree = ast.parse(views)
        targets = {'QuestionListView', 'QuestionDetailView', 'QuestionCodingConfigView',
                   'QuizGradingDetailView', 'QuizGradingListView',
                   'QuestionNumericRuleView', 'QuestionKeywordView'}
        classes = {n.name: n for n in tree.body if isinstance(n, ast.ClassDef)}
        for name in targets:
            with self.subTest(view=name):
                assignments = [n for n in classes[name].body
                               if isinstance(n, ast.Assign)
                               and any(isinstance(t, ast.Name) and t.id == 'permission_classes'
                                       for t in n.targets)]
                self.assertEqual(len(assignments), 1)
                roles = ast.unparse(assignments[0].value)
                self.assertIn('IsInstructor', roles)
                self.assertIn('IsAdmin', roles)
                self.assertNotIn('IsStudent', roles)

    def test_hidden_coding_tests_not_exposed_in_student_metadata(self):
        repo = (SOURCE.parent / 'repository.py').read_text('utf-8')
        self.assertIn("if case.get('hidden') is False", repo)
        self.assertIn("'languages': [x for x in TRUSTED_CODING_LANGUAGES", repo)


if __name__ == '__main__':
    unittest.main()
