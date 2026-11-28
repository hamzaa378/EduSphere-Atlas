"""No-Oracle unit tests for authorized, public-only assignment example disclosure."""
import ast
import copy
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from core.exceptions import ValidationError, PermissionDeniedError, NotFoundError

SOURCE = Path(__file__).resolve().parents[1] / 'services.py'


def isolated_service(deps):
    tree=ast.parse(SOURCE.read_text(encoding='utf-8'))
    obj=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='AssignmentService')
    fn=copy.deepcopy(next(n for n in obj.body if isinstance(n,ast.FunctionDef) and n.name=='public_coding_samples'))
    fn.decorator_list=[]
    exec(compile(ast.fix_missing_locations(ast.Module(body=[fn],type_ignores=[])),str(SOURCE),'exec'),deps)
    return deps['public_coding_samples']


class PublicSamplesTests(unittest.TestCase):
    def deps(self):
        cfg={'languages':['python'],'tests':[
            {'input':'4\n','expected_output':'16\n','weight':1,'hidden':False},
            {'input':'SECRET_INPUT\n','expected_output':'SECRET_EXPECTED\n','weight':5,'hidden':True},
            {'input':'-3\n','expected_output':'9\n','weight':1,'hidden':False},
        ]}
        return {
            'Roles':SimpleNamespace(STUDENT='STUDENT',INSTRUCTOR='INSTRUCTOR'),
            'validate_positive_integer':lambda value,name:None,
            'get_assignment':Mock(return_value={'offering_id':82,'submission_mode':'CODE_ONLY'}),
            'student_has_assignment_offering':Mock(return_value=True),
            'instructor_owns_offering':Mock(return_value=True),
            'get_coding_config':Mock(return_value={'coding_config':json.dumps(cfg)}),
            'parse_config':json.loads,
            'NotFoundError':NotFoundError,'ValidationError':ValidationError,
            'PermissionDeniedError':PermissionDeniedError,
        }

    def test_student_sees_only_public_examples_and_no_grading_metadata(self):
        deps=self.deps()
        result=isolated_service(deps)('STUDENT',4,None,48)
        self.assertEqual(result,{'samples':[
            {'input':'4\n','expected_output':'16\n'},
            {'input':'-3\n','expected_output':'9\n'}]})
        self.assertNotIn('SECRET_INPUT',json.dumps(result))
        self.assertNotIn('SECRET_EXPECTED',json.dumps(result))
        self.assertNotIn('weight',json.dumps(result))
        self.assertNotIn('hidden',json.dumps(result))

    def test_instructor_owning_course_sees_public_examples(self):
        deps=self.deps()
        self.assertEqual(len(isolated_service(deps)('INSTRUCTOR',None,2,48)['samples']),2)

    def test_non_enrolled_student_rejected_before_reading_config(self):
        deps=self.deps();deps['student_has_assignment_offering'].return_value=False
        with self.assertRaises(PermissionDeniedError):isolated_service(deps)('STUDENT',4,None,48)
        deps['get_coding_config'].assert_not_called()

    def test_unassigned_instructor_rejected_before_reading_config(self):
        deps=self.deps();deps['instructor_owns_offering'].return_value=False
        with self.assertRaises(PermissionDeniedError):isolated_service(deps)('INSTRUCTOR',None,9,48)
        deps['get_coding_config'].assert_not_called()

    def test_other_role_rejected(self):
        deps=self.deps()
        with self.assertRaises(PermissionDeniedError):isolated_service(deps)('ADMIN',None,None,48)
        deps['get_coding_config'].assert_not_called()

    def test_noncode_assignment_rejected(self):
        deps=self.deps();deps['get_assignment'].return_value={'offering_id':82,'submission_mode':'ANY'}
        with self.assertRaises(ValidationError):isolated_service(deps)('STUDENT',4,None,48)
        deps['get_coding_config'].assert_not_called()

    def test_missing_assignment_rejected(self):
        deps=self.deps();deps['get_assignment'].return_value=None
        with self.assertRaises(NotFoundError):isolated_service(deps)('STUDENT',4,None,48)
        deps['get_coding_config'].assert_not_called()

    def test_zero_public_samples_does_not_disclose_hidden_count(self):
        deps=self.deps();deps['get_coding_config'].return_value={'coding_config':json.dumps({'tests':[{'input':'secret','expected_output':'key','hidden':True}]})}
        self.assertEqual(isolated_service(deps)('STUDENT',4,None,48),{'samples':[]})

    def test_endpoint_requires_authentication_roles_and_no_cache(self):
        view=(SOURCE.parent/'views.py').read_text(encoding='utf-8')
        fragment=view.split('class AssignmentPublicSamplesView(APIView):',1)[1].split('\nclass ',1)[0]
        self.assertIn('authentication_classes = [LMSJWTAuthentication]',fragment)
        self.assertIn('permission_classes = [IsStudent | IsInstructor]',fragment)
        self.assertIn("'Cache-Control'] = 'private, no-store'",fragment)
        self.assertNotIn('coding_config',fragment)

    def test_routes_are_separate_from_instructor_private_config(self):
        urls=(SOURCE.parent/'urls.py').read_text(encoding='utf-8')
        self.assertIn("/public-samples/'",urls)
        self.assertIn("/coding-config/'",urls)


if __name__=='__main__':unittest.main()
