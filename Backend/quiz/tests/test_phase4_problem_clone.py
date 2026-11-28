"""Instructor authorizations and atomic coding problem duplication contract."""
import ast, json
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock

SOURCE=Path(__file__).resolve().parents[1]/'services.py'
TREE=ast.parse(SOURCE.read_text(encoding='utf-8'))
CLASS=next(x for x in TREE.body if isinstance(x,ast.ClassDef) and x.name=='QuizService')
CLONE=next(x for x in CLASS.body if isinstance(x,ast.FunctionDef) and x.name=='clone_coding_question')

class ValidationError(Exception): pass
class NotFoundError(Exception): pass
class PermissionDeniedError(Exception): pass
class BusinessRuleError(Exception): pass
class CodingConfigurationError(Exception): pass

class Roles: INSTRUCTOR='INSTRUCTOR'; ADMIN='ADMIN'

def fixture():
    env={'Roles': Roles, 'ValidationError': ValidationError,'NotFoundError':NotFoundError,
         'PermissionDeniedError':PermissionDeniedError,'BusinessRuleError':BusinessRuleError,
         'CodingConfigurationError':CodingConfigurationError,
         'validate_positive_integer':lambda value,key: value if int(value)>0 else None,
         'require_role':lambda role,allowed: role in allowed or (_ for _ in ()).throw(PermissionDeniedError()),
         'get_question':Mock(return_value={'question_type':'CODING','question_text':'Sum numbers','coding_config':'{"languages":["python"],"tests":[]}'}),
         'question_access_for_instructor':Mock(return_value=True),
         'parse_config':json.loads,'validate_config':lambda value:value,
         'set_coding_config':Mock(return_value=1),'json':json,'atomic_oracle':lambda f:f}
    fn=ast.FunctionDef(name=CLONE.name,args=CLONE.args,body=CLONE.body,decorator_list=[],returns=None,type_comment=None)
    env['QuizService']=SimpleNamespace(create_question=Mock(return_value={'question_id':800}))
    exec(compile(ast.fix_missing_locations(ast.Module(body=[fn],type_ignores=[])),str(SOURCE),'exec'),env)
    return env

class CloneTests(TestCase):
    def test_unprivileged_role_rejected_without_sql(self):
        env=fixture()
        with self.assertRaises(PermissionDeniedError):env['clone_coding_question']('STUDENT',4,None,100)
        env['get_question'].assert_not_called()

    def test_outside_instructor_bank_rejected(self):
        env=fixture();env['question_access_for_instructor'].return_value=False
        with self.assertRaises(PermissionDeniedError):env['clone_coding_question']('INSTRUCTOR',4,3,100)
        env['QuizService'].create_question.assert_not_called()

    def test_non_coding_problem_rejected(self):
        env=fixture();env['get_question'].return_value={'question_type':'MCQ_SINGLE'}
        with self.assertRaises(ValidationError):env['clone_coding_question']('ADMIN',4,None,100)

    def test_copy_is_separate_and_preserves_hidden_tests(self):
        env=fixture(); sample={'languages':['python'],'tests':[{'input':'secret','expected_output':'4','weight':2,'hidden':True}]}
        env['get_question'].return_value={'question_type':'CODING','question_text':'Sum','coding_config':json.dumps(sample)}
        result=env['clone_coding_question']('INSTRUCTOR',4,3,200)
        self.assertEqual(result['question_id'],800)
        self.assertEqual(result['source_question_id'],200)
        self.assertEqual(env['QuizService'].create_question.call_args.args,(4,'Sum (copy)','CODING'))
        self.assertEqual(env['set_coding_config'].call_args.args[0],800)
        self.assertEqual(json.loads(env['set_coding_config'].call_args.args[1]),sample)
        self.assertNotIn('tests',result)
