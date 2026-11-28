"""Offline per-attempt ordering and instructor scope tests."""
import ast
import hashlib
import hmac
import pathlib
import random
import unittest
import contextlib
from unittest.mock import Mock

ROOT=pathlib.Path(__file__).resolve().parents[3]
SERVICES=ROOT/'Backend/quiz/services.py'


def extract(name,env):
    parsed=ast.parse(SERVICES.read_text())
    fn=next(x for x in parsed.body if isinstance(x,ast.FunctionDef) and x.name==name)
    exec(compile(ast.Module(body=[fn],type_ignores=[]),str(SERVICES),'exec'),env)
    return env[name]


def method(name,env):
    parsed=ast.parse(SERVICES.read_text())
    clazz=next(x for x in parsed.body if isinstance(x,ast.ClassDef) and x.name=='QuizService')
    fn=next(x for x in clazz.body if isinstance(x,ast.FunctionDef) and x.name==name)
    fn.decorator_list=[]
    exec(compile(ast.fix_missing_locations(ast.Module(body=[fn],type_ignores=[])),str(SERVICES),'exec'),env)
    return env[name]


class QuizRandomizationTests(unittest.TestCase):
    def test_order_deterministic_and_does_not_mutate_answer_objects(self):
        data=[{'question_id':i,'question_order':i,'question_text':str(i),'options':[{'option_text':'public'}]} for i in range(1,13)]
        env={'hmac':hmac,'hashlib':hashlib,'random':random}
        fn=extract('_student_question_shuffle',env)
        first=fn(data,165,300,'fake-secret')
        self.assertEqual(first,fn(data,165,300,'fake-secret'))
        self.assertEqual({x['question_id'] for x in first},{x['question_id'] for x in data})
        self.assertEqual([x['question_order'] for x in first],list(range(1,13)))
        self.assertNotEqual([x['question_id'] for x in first],list(range(1,13)))
        self.assertNotEqual([x['question_id'] for x in first],[x['question_id'] for x in fn(data,165,301,'fake-secret')])
        self.assertEqual([x['question_order'] for x in data],list(range(1,13)))
        self.assertTrue(all('is_correct' not in q for q in first))

    def test_teacher_only_toggle_and_existing_attempt_lock(self):
        class Roles:
            INSTRUCTOR='INSTRUCTOR'
        class PermissionDeniedError(Exception):pass
        class ValidationError(Exception):pass
        class NotFoundError(Exception):pass
        def require_role(role,allowed):
            if role not in allowed:raise PermissionDeniedError()
        env={'Roles':Roles,'require_role':require_role,
             'ValidationError':ValidationError,'PermissionDeniedError':PermissionDeniedError,
             'NotFoundError':NotFoundError,'get_quiz_context':Mock(return_value={'offering_id':3}),
             'instructor_owns_offering':Mock(return_value=True),'quiz_has_attempts':Mock(return_value=False),
             'oracle_transaction':contextlib.nullcontext,'update_question_randomization':Mock(return_value=1)}
        fn=method('question_randomization',env)
        with self.assertRaises(PermissionDeniedError):fn(4,'STUDENT',165,'Y')
        env['instructor_owns_offering'].return_value=False
        with self.assertRaises(PermissionDeniedError):fn(4,'INSTRUCTOR',165,'Y')
        env['instructor_owns_offering'].return_value=True
        env['quiz_has_attempts'].return_value=True
        with self.assertRaises(ValidationError):fn(4,'INSTRUCTOR',165,'Y')
        env['update_question_randomization'].assert_not_called()
        env['quiz_has_attempts'].return_value=False
        self.assertEqual(fn(4,'INSTRUCTOR',165,'Y')['randomize_questions'],'Y')
        env['update_question_randomization'].return_value=0
        with self.assertRaises(ValidationError):fn(4,'INSTRUCTOR',165,'N')


if __name__=='__main__':unittest.main()
