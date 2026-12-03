"""Portable security regression tests. No Django, ODBC, Oracle or Docker needed."""
import ast
import contextlib
import copy
import importlib.util
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[1]

class ValidationError(Exception): pass
class PermissionDeniedError(Exception): pass
class NotFoundError(Exception): pass
class BusinessRuleError(Exception): pass
class DatabaseError(Exception): pass


def load_method(filename, class_name, method_name, env):
    module = ast.parse((ROOT / filename).read_text('utf-8'))
    parent = next(n for n in module.body if isinstance(n, ast.ClassDef) and n.name == class_name)
    f = copy.deepcopy(next(n for n in parent.body if isinstance(n, ast.FunctionDef) and n.name == method_name))
    f.decorator_list = []
    exec(compile(ast.fix_missing_locations(ast.Module(body=[f], type_ignores=[])), str(filename), 'exec'), env)
    return env[method_name]


class Role:
    INSTRUCTOR='INSTRUCTOR'
    ADMIN='ADMIN'
    STUDENT='STUDENT'


def require_role(actual, permitted):
    if actual not in permitted: raise PermissionDeniedError('not permitted')


def require_id(value, field):
    if isinstance(value, bool) or not str(value).isdigit() or int(value) < 1:
        raise ValidationError(f'invalid {field}')


class GradeIntegrity(unittest.TestCase):
    def setUp(self):
        from decimal import Decimal, InvalidOperation
        self.record = Mock(return_value={'message':'ok'})
        self.link = Mock(return_value=True)
        self.env = {
            'Decimal':Decimal,'InvalidOperation':InvalidOperation,
            'Roles':Role,'require_role':require_role,
            'ValidationError':ValidationError,'PermissionDeniedError':PermissionDeniedError,
            'NotFoundError':NotFoundError,'BusinessRuleError':BusinessRuleError,
            'validate_required':lambda v,k: None if v is not None else (_ for _ in ()).throw(ValidationError(k)),
            'validate_positive_integer':require_id,
            'get_component_context':lambda id:{'offering_id':10,'component_type':'ASSIGNMENT','max_marks':100},
            'get_enrollment_context':lambda id:{'offering_id':10,'student_id':54,'enrollment_status':'ENROLLED'},
            'instructor_owns_offering':lambda i,o:i == 77 and o==10,
            'record_mark':self.record,'submission_belongs_to_mark':self.link,
            'oracle_transaction':contextlib.nullcontext,
            'fetch_one':Mock(side_effect=[{'enrollment_id':5},None]),
            '_t':lambda name:'EDUSPHERE_OWNER.'+name,
            'log_activity':lambda **k: None,
            'ActivityTypes':type('Act',(),{'MARK_RECORDED':'MARK_RECORDED'}),
        }
        self.call=load_method('academics/services.py','GradeService','record_mark',self.env)
        self.env['record_mark'] = self.record  # restore repository dependency after AST extraction

    def grade(self,value,sub=None):
        return self.call(user_id=3,user_role='INSTRUCTOR',component_id=4,enrollment_id=5,
                         marks_obtained=value,graded_submission_id=sub,instructor_id=77)

    def test_legitimate_mark(self):
        self.grade('88.50',9)
        self.record.assert_called_once()
        self.assertEqual(self.record.call_args.args[2],88.5)
        self.assertEqual(self.link.call_count,2)
        self.link.assert_called_with(9,4,54)

    def test_existing_mark_requires_independent_amendment(self):
        self.env['fetch_one'].side_effect=[{'enrollment_id':5},{'mark_id':9}]
        with self.assertRaises(BusinessRuleError):self.grade(88,9)
        self.record.assert_not_called()

    def test_no_nan_infinite_negative_oversize_boolean_or_excess_precision(self):
        for value in ['NaN','Infinity','-Infinity',-1,'100.01','88.999',True,False]:
            with self.subTest(value=value), self.assertRaises(ValidationError):self.grade(value)
        self.record.assert_not_called()

    def test_no_cross_student_submission_reference(self):
        self.link.return_value=False
        with self.assertRaises(ValidationError):self.grade(77,9)
        self.record.assert_not_called()

    def test_no_unauthorized_instructor(self):
        with self.assertRaises(PermissionDeniedError):
            self.call(3,'INSTRUCTOR',4,5,80,instructor_id=999)
        self.record.assert_not_called()

    def test_practice_marks_are_not_accepted_as_official_quiz_marks(self):
        self.env['get_component_context']=lambda id:{'offering_id':10,'component_type':'QUIZ','max_marks':100}
        f=load_method('academics/services.py','GradeService','record_mark',self.env)
        self.env['record_mark'] = self.record
        with self.assertRaises(BusinessRuleError):f(3,'INSTRUCTOR',4,5,80,instructor_id=77)
        self.record.assert_not_called()


class SensitiveQuizPayload(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        module=types.ModuleType('core.exceptions');module.DatabaseError=DatabaseError
        original=sys.modules.get('core.exceptions');sys.modules['core.exceptions']=module
        try:
            spec=importlib.util.spec_from_file_location('quiz_guard26',ROOT/'quiz/privacy_guard.py')
            guard=importlib.util.module_from_spec(spec);spec.loader.exec_module(guard)
        finally:
            if original is None:sys.modules.pop('core.exceptions',None)
            else:sys.modules['core.exceptions']=original
        cls.guard=staticmethod(guard.assert_student_quiz_payload_safe)

    def test_normal_student_questions_and_public_samples_allowed(self):
        self.guard({'questions':[{'question_text':'Explain 2+2','options':[{'option_text':'3'}],
                                  'sample_tests':[{'input':'1','expected_output':'1'}]}]})

    def test_recursive_secret_keys_blocked(self):
        for key in ['is_correct','match_key','answer_key','coding_config','keyword_text','hidden_tests',
                    'rubric_scores','final_marks','expected_value','correct_answer']:
            with self.subTest(key=key),self.assertRaises(DatabaseError):
                self.guard({'questions':[{'options':[{'public':'value',key:'SECRET'}]}]})


class StudentAssignmentPayload(unittest.TestCase):
    def test_official_assignment_unreleased_scores_redacted_at_sql_boundary(self):
        src=(ROOT/'assignments/repository.py').read_text('utf-8')
        sql=src[src.index('def get_student_submissions('):src.index('def instructor_owns_offering(')]
        for field in ('AUTO_MARKS','AUTO_FEEDBACK','JUDGE_STATUS','PRACTICE_MARKS','RUBRIC_TOTAL','RUBRIC_SCORES'):
            self.assertIn(f'CASE WHEN a.COMPONENT_ID IS NULL THEN',sql)
            self.assertIn(f's.{field}',sql)
        self.assertIn('s.STUDENT_ID=?',sql)
        self.assertIn('s.ASSIGNMENT_ID=?',sql)

    def test_submission_binding_to_student_and_assessment_component(self):
        src=(ROOT/'academics/repository.py').read_text('utf-8')
        f=src[src.index('def submission_belongs_to_mark('):src.index('def record_mark(')]
        self.assertIn('sub.SUBMISSION_ID=?',f)
        self.assertIn('a.COMPONENT_ID=?',f)
        self.assertIn('sub.STUDENT_ID=?',f)


class APICachePolicy(unittest.TestCase):
    def test_middleware_applies_to_all_api_responses_and_excludes_app(self):
        fake_cache=types.ModuleType('django.utils.cache')
        fake_cache.patch_vary_headers=lambda resp, names: resp.__setitem__('Vary',', '.join(names))
        sys.modules['django']=types.ModuleType('django')
        sys.modules['django.utils']=types.ModuleType('django.utils')
        sys.modules['django.utils.cache']=fake_cache
        try:
            spec=importlib.util.spec_from_file_location('headers26',ROOT/'core/security_headers.py')
            module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        finally:
            for key in ('django.utils.cache','django.utils','django'):sys.modules.pop(key,None)
        class FakeResponse(dict): status_code=200
        mw=module.PrivateAPIResponseMiddleware(lambda req: FakeResponse())
        r=mw(types.SimpleNamespace(path_info='/api/marks/my/'))
        self.assertIn('no-store',r['Cache-Control'])
        self.assertIn('Authorization',r['Vary'])
        self.assertEqual(r['Referrer-Policy'],'no-referrer')
        self.assertNotIn('Cache-Control',mw(types.SimpleNamespace(path_info='/index.html')))

    def test_quiz_content_view_uses_fail_closed_guard(self):
        src=(ROOT/'quiz/views.py').read_text('utf-8')
        self.assertIn('assert_student_quiz_payload_safe(result)',src)


class AuthAndDiagnosticControls(unittest.TestCase):
    def test_detailed_database_health_is_admin_only(self):
        src=(ROOT/'core/views.py').read_text('utf-8')
        part=src[src.index('class DatabaseHealthView'):src.index('class VersionView')]
        self.assertIn('permission_classes = [IsAdmin]',part)
        self.assertNotIn('authentication_classes = []',part)
        self.assertIn('authentication_classes = []',src[src.index('class HealthView'):src.index('class DatabaseHealthView')])

    def test_login_refresh_throttling_and_forwarded_header_policy(self):
        src=(ROOT/'accounts/views.py').read_text('utf-8')
        self.assertIn("scope='login';ip_limit=10;window=60",src)
        self.assertIn("scope='refresh';ip_limit=30;window=60",src)
        self.assertIn('throttle_classes = [LoginThrottle]',src)
        self.assertIn('throttle_classes = [RefreshThrottle]',src)
        self.assertNotIn('HTTP_X_FORWARDED_FOR',src)
        settings=(ROOT/'edusphere/settings.py').read_text('utf-8')
        self.assertIn('"NUM_PROXIES": 0',settings)

    def test_database_driver_errors_are_not_echoed_to_clients(self):
        src=(ROOT/'core/exception_handler.py').read_text('utf-8')
        self.assertIn('if isinstance(exc, DatabaseError)',src)
        self.assertIn('public_message = (',src)
        self.assertIn('message=public_message',src)
        self.assertIn("logger.error('Database request failed",src)

    def test_production_config_does_not_default_to_insecure_debug(self):
        settings=(ROOT/'edusphere/settings.py').read_text('utf-8')
        self.assertIn('os.getenv("DEBUG", "False")',settings)
        self.assertIn('if not DEBUG and SECRET_KEY',settings)
        self.assertIn('if not DEBUG and JWT_SECRET',settings)

if __name__ == "__main__":
    unittest.main(verbosity=2)
