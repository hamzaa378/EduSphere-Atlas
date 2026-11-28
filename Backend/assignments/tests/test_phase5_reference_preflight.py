"""Instructor reference-solution permission and no-write contract."""
import ast
import copy
from decimal import Decimal
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from core.exceptions import ValidationError, NotFoundError, PermissionDeniedError, BusinessRuleError
from quiz.coding_judge import CodingConfigurationError, JudgeUnavailable

SOURCE = Path(__file__).resolve().parents[1] / 'services.py'


def service_with_dependencies(deps):
    tree=ast.parse(SOURCE.read_text())
    obj=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='AssignmentService')
    fn=copy.deepcopy(next(n for n in obj.body if isinstance(n,ast.FunctionDef)
                          and n.name=='preflight_reference_solution'))
    fn.decorator_list=[]
    exec(compile(ast.fix_missing_locations(ast.Module(body=[fn],type_ignores=[])),str(SOURCE),'exec'), deps)
    return deps['preflight_reference_solution']


class ReferencePreflightTests(unittest.TestCase):
    def deps(self):
        config={'languages':['python'],'tests':[{'input':'4', 'expected_output':'16', 'weight':1}]}
        import json
        return {
            'validate_positive_integer':lambda value,name:None,
            'get_assignment':Mock(return_value={'offering_id':3,'submission_mode':'CODE_ONLY'}),
            'instructor_owns_offering':Mock(return_value=True),
            'get_coding_config':Mock(return_value={'coding_config':json.dumps(config)}),
            'parse_config':lambda raw:json.loads(raw),
            'validate_submission':lambda a, allowed:a if a['language'] in allowed else (_ for _ in ()).throw(CodingConfigurationError('Unsupported')),
            'evaluate_code':Mock(return_value=(Decimal('100.00'),True,'Passed 1/1 test cases.')),
            'Decimal':Decimal,'json':json,
            'ValidationError':ValidationError,'NotFoundError':NotFoundError,
            'PermissionDeniedError':PermissionDeniedError,'BusinessRuleError':BusinessRuleError,
            'CodingConfigurationError':CodingConfigurationError,'JudgeUnavailable':JudgeUnavailable,
        }

    def test_owned_assignment_reference_passes_without_any_write(self):
        d=self.deps(); fn=service_with_dependencies(d)
        out=fn(8,28,'python','print(16)')
        self.assertEqual((out['all_passed'],out['weighted_percent'],out['saved'],out['official_marks_updated']),
                         (True,100.0,False,False))
        d['evaluate_code'].assert_called_once()
        self.assertEqual(out['total_cases'],1)

    def test_cross_course_instructor_is_denied_before_fetching_test_cases(self):
        d=self.deps();d['instructor_owns_offering'].return_value=False
        with self.assertRaises(PermissionDeniedError):service_with_dependencies(d)(6,28,'python','print(16)')
        d['get_coding_config'].assert_not_called()
        d['evaluate_code'].assert_not_called()

    def test_noncode_assignment_and_invalid_language_are_rejected(self):
        d=self.deps();d['get_assignment'].return_value={'offering_id':3,'submission_mode':'ANY'}
        with self.assertRaises(ValidationError):service_with_dependencies(d)(8,28,'python','print(16)')
        d=self.deps()
        with self.assertRaises(ValidationError):service_with_dependencies(d)(8,28,'ruby','puts 16')
        d['evaluate_code'].assert_not_called()

    def test_judge_outage_is_retryable_and_no_result_is_written(self):
        d=self.deps();d['evaluate_code'].side_effect=JudgeUnavailable('down')
        with self.assertRaises(BusinessRuleError):service_with_dependencies(d)(8,28,'python','print(16)')

    def test_view_is_restricted_to_instructors(self):
        view=(SOURCE.parent/'views.py').read_text()
        self.assertIn('class AssignmentReferencePreflightView(APIView)',view)
        self.assertIn('permission_classes = [IsInstructor]',view.split('class AssignmentReferencePreflightView(APIView)',1)[1].split('\nclass ',1)[0])

if __name__=='__main__':unittest.main()
