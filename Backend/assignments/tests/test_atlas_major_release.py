"""Offline contract/behavior tests for Atlas Major Phase 1.
No live Oracle, Django, browser or Docker instance is implied by a pass.
"""
import ast
import contextlib
import copy
from decimal import Decimal
import importlib.util
import json
import os
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import Mock, patch

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'Backend'))
from core.exceptions import ValidationError, PermissionDeniedError, NotFoundError, BusinessRuleError
from assignments.submission_content import prepare_submission, MAX_FILE_BYTES
from quiz.coding_judge import CodingConfigurationError, JudgeUnavailable


class FakeUpload:
    def __init__(self,data=b'data',name='report.pdf'):
        self.data,self.size,self.name=data,len(data),name
    def chunks(self):
        for j in range(0,len(self.data),65536):
            yield self.data[j:j+65536]


def method(name,env):
    file=ROOT/'Backend/assignments/services.py'
    tree=ast.parse(file.read_text())
    klass=next(x for x in tree.body if isinstance(x,ast.ClassDef) and x.name=='AssignmentService')
    fn=copy.deepcopy(next(x for x in klass.body if isinstance(x,ast.FunctionDef) and x.name==name))
    fn.decorator_list=[]
    exec(compile(ast.fix_missing_locations(ast.Module(body=[fn],type_ignores=[])),str(file),'exec'),env)
    return env[name]


class StoreValidationTests(unittest.TestCase):
    def test_text_is_a_database_content_field_not_url(self):
        out=prepare_submission('TEXT','hello world')
        self.assertEqual((out['kind'],out['content'],out['file_bytes']),('TEXT','hello world',None))
        with self.assertRaises(ValidationError):prepare_submission('TEXT','')
        with self.assertRaises(ValidationError):prepare_submission('TEXT','a'*40001)
        with self.assertRaises(ValidationError):prepare_submission('LEGACY_URL','https://example.com')

    def test_code_language_validation(self):
        out=prepare_submission('CODE','print(3)','python')
        self.assertEqual(out['language'],'python')
        for language in ('bash','powershell','../../bin/sh'):
            with self.subTest(language=language),self.assertRaises(ValidationError):
                prepare_submission('CODE','echo test',language)
        with self.assertRaises(ValidationError):prepare_submission('CODE','print(1)','python',FakeUpload())

    def test_file_binary_is_preserved_and_bounded(self):
        content=b'%PDF-1.4\n\x00\xfftest\n%%EOF'
        out=prepare_submission('FILE',uploaded_file=FakeUpload(content,'sample.pdf'))
        self.assertEqual(out['file_bytes'],content)
        self.assertEqual(out['file_name'],'sample.pdf')
        for bad in ('tool.exe','../report.pdf','folder\\evil.pdf','a'*256+'.pdf'):
            with self.subTest(bad=bad),self.assertRaises(ValidationError):
                prepare_submission('FILE',uploaded_file=FakeUpload(content,bad))
        with self.assertRaises(ValidationError):
            prepare_submission('FILE',uploaded_file=FakeUpload(b'x'*(MAX_FILE_BYTES+1)))


class ServiceContractTests(unittest.TestCase):
    def setUp(self):
        # The legacy extracted service fixtures do not initialize Django.
        # The live Stage34 gate must retain governance, so isolate only these tests.
        guard = patch.dict(os.environ, {"EDU73_GRADE_GOVERNANCE_ENABLED": "0"})
        guard.start()
        self.addCleanup(guard.stop)

    def base(self):
        role=types.SimpleNamespace(STUDENT='STUDENT',INSTRUCTOR='INSTRUCTOR',ADMIN='ADMIN')
        base={'Roles':role,'ValidationError':ValidationError,'PermissionDeniedError':PermissionDeniedError,
              'BusinessRuleError':BusinessRuleError,'NotFoundError':NotFoundError,
              'validate_positive_integer':lambda a,n:None,
              'require_role':lambda a,b:None if a in b else (_ for _ in ()).throw(PermissionDeniedError()),
              'get_assignment':Mock(return_value={'offering_id':3,'submission_mode':'CODE_ONLY',
                  'component_id':None,'practice_max_marks':10,'allow_resubmission':'Y'}),
              'student_has_assignment_offering':Mock(return_value=True),
              'get_coding_config':Mock(return_value={'coding_config':json.dumps({'languages':['python'],
                      'tests':[{'input':'4','expected_output':'16','weight':1,'hidden':True}]})}),
              'parse_config':lambda raw:json.loads(raw),'validate_submission':lambda answer,allowed:answer,
              'evaluate_code':Mock(return_value=(Decimal('7.50'),False,'Passed 3/4 test cases')),
              'prepare_submission':prepare_submission,'json':json,'Decimal':Decimal,
              'validate_key':lambda key:key,'payload_digest':lambda submission:'a'*64,
              'replay_result':lambda record,digest:record,
              'get_idempotent_submission':Mock(return_value=None),
              'insert_idempotent_submission':Mock(),
              'CodingConfigurationError':CodingConfigurationError,'JudgeUnavailable':JudgeUnavailable,
              'oracle_transaction':contextlib.nullcontext,
              'lock_assignment_for_submission':Mock(),
              'get_latest_submission_version':Mock(return_value=1),
              'create_submission':Mock(return_value=1),
              'log_activity':Mock(),'ActivityTypes':types.SimpleNamespace(ASSIGNMENT_SUBMITTED='SUBMISSION'),
              'get_component':Mock(),
              'instructor_owns_offering':Mock(return_value=True),
              'get_submission_content':Mock(return_value={'submission_id':6,'student_id':7,
                  'submission_text':'private answer','submission_kind':'TEXT'}),
              'run_custom_code':Mock(return_value={'stdout':'49','status':'success'}),
              'assignment_has_submissions':Mock(return_value=False),
              'update_coding_config':Mock(),
              'offering_assignment_analytics':Mock(return_value=[{'submission_versions':2}])}
        return base

    def test_coding_submission_uses_judge_and_stores_new_version_atomically(self):
        env=self.base(); fn=method('submit_assignment',env)
        result=fn(13,7,'STUDENT',28,'CODE','print(2)','python')
        self.assertEqual(result['submission_version'],2)
        self.assertEqual(result['auto_marks'],7.5)
        self.assertEqual(result['official_marks_updated'],False)
        env['lock_assignment_for_submission'].assert_called_once_with(28)
        env['create_submission'].assert_called_once()
        self.assertEqual(env['create_submission'].call_args.kwargs['is_practice'],True)
        self.assertFalse(env['get_component'].called)
        env['evaluate_code'].assert_called_once()

    def test_changed_config_after_judge_rejects_submission(self):
        env=self.base(); original=env['get_coding_config'].return_value
        env['get_coding_config'].side_effect=[original,{'coding_config':'changed'}]
        with self.assertRaises(BusinessRuleError):method('submit_assignment',env)(13,7,'STUDENT',28,'CODE','print(2)','python')
        env['create_submission'].assert_not_called()

    def test_private_case_evidence_not_returned_to_student(self):
        env=self.base()
        def grade(*args,instructor_diagnostics):
            instructor_diagnostics.append(dict(case_number=1,hidden=True,weight=1,outcome='pass',earned_weight=1))
            return Decimal('10'),True,'Passed 1/1 test cases.'
        env['evaluate_code'].side_effect=grade
        with patch.dict(os.environ,{'QUIZ_JUDGE_PRIVATE_VERDICT_HISTORY':'true'}),patch('quiz.verdict_history.append_history') as append:
            result=method('submit_assignment',env)(13,7,'STUDENT',28,'CODE','print(2)','python')
        append.assert_called_once();self.assertEqual(append.call_args.args[2],{'assignment_id':28,'student_id':7,'version':2})
        self.assertNotIn('case_number',str(result));self.assertNotIn('hidden',str(result))

    def test_governance_enabled_blocks_official_member_before_writes(self):
        env=self.base(); fn=method('submit_assignment',env)
        member=Mock(return_value=True)
        module=types.ModuleType('academic_suite.phase73_group_repository')
        module.official_member=member
        with patch.dict(os.environ, {'EDU73_GRADE_GOVERNANCE_ENABLED':'1'}), patch.dict(sys.modules, {module.__name__:module}):
            with self.assertRaises(BusinessRuleError):
                fn(13,7,'STUDENT',28,'CODE','print(2)','python')
        member.assert_called_once_with(28,7)
        env['lock_assignment_for_submission'].assert_called_once_with(28)
        env['create_submission'].assert_not_called()
        env['insert_idempotent_submission'].assert_not_called()
        env['log_activity'].assert_not_called()

    def test_governance_enabled_allows_nonmember(self):
        env=self.base(); fn=method('submit_assignment',env)
        module=types.ModuleType('academic_suite.phase73_group_repository')
        module.official_member=Mock(return_value=False)
        with patch.dict(os.environ, {'EDU73_GRADE_GOVERNANCE_ENABLED':'1'}), patch.dict(sys.modules, {module.__name__:module}):
            result=fn(13,7,'STUDENT',28,'CODE','print(2)','python')
        module.official_member.assert_called_once_with(28,7)
        self.assertEqual(result['submission_version'],2)
        env['create_submission'].assert_called_once()

    def test_judge_outage_does_not_store_or_consume_attempt(self):
        env=self.base();env['evaluate_code'].side_effect=JudgeUnavailable()
        fn=method('submit_assignment',env)
        with self.assertRaises(BusinessRuleError):fn(13,7,'STUDENT',28,'CODE','print(2)','python')
        env['create_submission'].assert_not_called()
        env['lock_assignment_for_submission'].assert_not_called()

    def test_student_cannot_read_another_student_submission(self):
        env=self.base();fn=method('submission_content',env)
        with self.assertRaises(PermissionDeniedError):fn('STUDENT',11,None,28,6)
        self.assertEqual(fn('STUDENT',7,None,28,6)['submission_text'],'private answer')
        env['student_has_assignment_offering'].return_value=False
        with self.assertRaises(PermissionDeniedError):fn('STUDENT',7,None,28,6)

    def test_teacher_analytics_requires_offering_ownership(self):
        env=self.base();env['instructor_owns_offering'].return_value=False
        fn=method('offering_insights',env)
        with self.assertRaises(PermissionDeniedError):fn(5,3)
        env['offering_assignment_analytics'].assert_not_called()

    def test_student_language_endpoint_returns_no_hidden_tests(self):
        env=self.base(); fn=method('enabled_languages',env)
        out=fn('STUDENT',7,None,28)
        self.assertEqual(out,{'languages':['python']})
        self.assertNotIn('tests',str(out))


if __name__=='__main__':unittest.main()
