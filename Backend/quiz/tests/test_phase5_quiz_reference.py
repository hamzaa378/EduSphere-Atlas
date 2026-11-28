"""Quiz instructor-only reference checking, with no Oracle side effects."""
import ast
import copy
import json
import sys
from decimal import Decimal
from pathlib import Path
import unittest
from unittest.mock import Mock

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'services.py'
sys.path.insert(0,str(ROOT.parent))


def isolated_method(deps):
    tree=ast.parse(SOURCE.read_text())
    klass=next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name=='QuizService')
    fn=copy.deepcopy(next(n for n in klass.body if isinstance(n,ast.FunctionDef)
                          and n.name=='preflight_coding_reference'))
    fn.decorator_list=[]
    exec(compile(ast.fix_missing_locations(ast.Module(body=[fn],type_ignores=[])),str(SOURCE),'exec'),deps)
    return deps['preflight_coding_reference']


class QuizReferenceChecks(unittest.TestCase):
    def deps(self):
        from core.exceptions import ValidationError, PermissionDeniedError, NotFoundError, BusinessRuleError
        from quiz.coding_judge import CodingConfigurationError, JudgeUnavailable
        return {
            'Roles':type('Roles',(),{'INSTRUCTOR':'INSTRUCTOR','ADMIN':'ADMIN'}),
            'require_role':lambda role, allowed:None if role in allowed else (_ for _ in ()).throw(PermissionDeniedError('wrong role')),
            'validate_positive_integer':lambda val,name:None,
            'get_question':Mock(return_value={'question_type':'CODING','coding_config':json.dumps({'languages':['python'], 'tests':[{'input':'1','expected_output':'1','weight':1}]})}),
            'question_access_for_instructor':Mock(return_value=True),
            'parse_config':lambda raw:json.loads(raw),
            'validate_submission':lambda obj, allowed:obj,
            'evaluate_code':Mock(return_value=(Decimal('100'),True,'Passed 1/1 test cases.')),
            'Decimal':Decimal,'json':json,'ValidationError':ValidationError,
            'PermissionDeniedError':PermissionDeniedError,'NotFoundError':NotFoundError,
            'BusinessRuleError':BusinessRuleError,'CodingConfigurationError':CodingConfigurationError,
            'JudgeUnavailable':JudgeUnavailable,
        }

    def test_teacher_can_validate_saved_key_without_database_writes(self):
        d=self.deps(); res=isolated_method(d)('INSTRUCTOR',12,5,8,'python','print(1)')
        self.assertEqual((res['all_passed'],res['weighted_percent'],res['saved'],res['official_marks_updated']),
                         (True,100.0,False,False))
        d['evaluate_code'].assert_called_once()

    def test_wrong_course_or_student_role_is_rejected(self):
        d=self.deps();d['question_access_for_instructor'].return_value=False
        with self.assertRaises(d['PermissionDeniedError']):isolated_method(d)('INSTRUCTOR',12,5,8,'python','print(1)')
        d['evaluate_code'].assert_not_called()
        d=self.deps()
        with self.assertRaises(d['PermissionDeniedError']):isolated_method(d)('STUDENT',12,0,0,'python','print(1)')
        d['get_question'].assert_not_called()

    def test_unsupported_question_type_is_rejected(self):
        d=self.deps();d['get_question'].return_value={'question_type':'MCQ_SINGLE','coding_config':None}
        with self.assertRaises(d['ValidationError']):isolated_method(d)('ADMIN',12,0,0,'python','print(1)')

    def test_ui_endpoints_are_instructor_authorized_and_no_store(self):
        view=(ROOT/'views.py').read_text();section=view.split('class QuestionCodingReferenceView(',1)[1].split('\nclass ',1)[0]
        self.assertIn('permission_classes = [IsInstructor | IsAdmin]',section)
        self.assertIn('class QuestionCodingReferenceView(NoStoreQuizAPIView)',view)
        self.assertIn('throttle_classes = [PrincipalPreflightThrottle]',section)


if __name__=='__main__':unittest.main()
