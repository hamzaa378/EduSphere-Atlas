"""Phase 7: offline, trustworthy regression for persistent variants and replay trace.

These tests do not connect to the main Oracle database or run untrusted code.
"""
import ast
import json
import pathlib
import unittest
from unittest.mock import Mock

from core.exceptions import ValidationError, BusinessRuleError
from quiz.variants import (validate_variant_config, build_variant, parse_snapshot,
                           apply_grading_snapshot, require_snapshot)
from quiz.project_bundle import pack
from quiz.judge import worker
from quiz.coding_judge import run_custom_code, CodingConfigurationError

ROOT=pathlib.Path(__file__).resolve().parents[3]
SRC=ROOT/'Backend/quiz/services.py'
CONFIG={'a_min':1,'a_max':20,'b_min':2,'b_max':10,'operation':'MULTIPLY','tolerance':'0.01'}
TEXT='Compute {{a}} {{op}} {{b}}.'


def extract_service(name, env):
    module=ast.parse(SRC.read_text('utf-8'))
    function=next(node for node in module.body if isinstance(node,ast.FunctionDef) and node.name==name)
    exec(compile(ast.Module(body=[function],type_ignores=[]),str(SRC),'exec'),env)
    return env[name]


class NumericVariants(unittest.TestCase):
    def test_validation_rejects_code_injection_and_inconsistent_templates(self):
        self.assertEqual(validate_variant_config(CONFIG,TEXT)['operation'],'MULTIPLY')
        malformed=[{**CONFIG,'operation':'__import__("os")'},
                   {**CONFIG,'a_min':True},
                   {**CONFIG,'a_min':10001},
                   {**CONFIG,'tolerance':'NaN'},
                   {**CONFIG,'b_max':1},
                   {**CONFIG,'another_key':1}]
        for config in malformed:
            with self.subTest(config=config),self.assertRaises(ValidationError):
                validate_variant_config(config,TEXT)
        with self.assertRaises(ValidationError):
            validate_variant_config(CONFIG,'Compute {{a}} * {{b}}.')

    def test_snapshot_contains_original_question_text_and_exact_correct_answer(self):
        picker=iter([2,3])
        variant=build_variant(CONFIG,TEXT,chooser=lambda max_:next(picker))
        self.assertEqual(variant,{'question_text':'Compute 3 × 5.','expected_value':'15','tolerance':'0.01'})
        payload={'version':1,'questions':{'4':variant}}
        self.assertEqual(parse_snapshot(json.dumps(payload))['4']['expected_value'],'15')
        for value in ('not json','[]','{"version":99,"questions":{}}',
                      '{"version":1,"questions":{"x":{"expected_value":"Infinity"}}}'):
            with self.subTest(value=value),self.assertRaises(BusinessRuleError):parse_snapshot(value)

    def test_grading_requires_exact_persisted_answer_not_generic_teacher_rule(self):
        question={'question_id':4,'question_text':TEXT,'question_type':'NUMERICAL',
                  'variant_config':json.dumps(CONFIG),
                  'numeric_rule':{'expected_value':'999','tolerance':'0'}}
        with self.assertRaises(BusinessRuleError):
            apply_grading_snapshot([dict(question)],None)
        with self.assertRaises(BusinessRuleError):
            require_snapshot([4],{})
        variant=build_variant(CONFIG,TEXT,chooser=lambda length:0)
        result=apply_grading_snapshot([dict(question)],{'4':variant})[0]
        self.assertEqual(result['numeric_rule']['expected_value'], '2')
        self.assertNotEqual(result['numeric_rule']['expected_value'], '999')
        self.assertEqual(question['numeric_rule']['expected_value'],'999')

    def test_start_snapshot_is_persisted_once_and_db_lock_is_used(self):
        source=[{'question_id':4,'question_type':'NUMERICAL','question_text':TEXT,
                 'variant_config':json.dumps(CONFIG)},
                {'question_id':5,'question_type':'MCQ_SINGLE','question_text':'Pick one','variant_config':None}]
        save=Mock(return_value=1)
        env={'lock_attempt_variant_snapshot':Mock(return_value={'variant_snapshot':None}),
             'get_quiz_variant_source':Mock(return_value=source),
             'json':json,'build_variant':build_variant,
             'save_attempt_variant_snapshot':save,'BusinessRuleError':BusinessRuleError}
        fn=extract_service('_initialize_variants_for_new_attempt',env)
        fn(42,77)
        env['lock_attempt_variant_snapshot'].assert_called_once_with(77)
        env['get_quiz_variant_source'].assert_called_once_with(42)
        args=save.call_args.args
        self.assertEqual(args[0],77)
        payload=json.loads(args[1]);self.assertEqual(set(payload['questions']),{'4'})
        self.assertNotIn('5',payload['questions'])
        env['lock_attempt_variant_snapshot'].return_value={'variant_snapshot':args[1]}
        fn(42,77)
        self.assertEqual(save.call_count,1)

    def test_repository_never_rewrites_existing_snapshot(self):
        repository=(ROOT/'Backend/quiz/repository.py').read_text()
        self.assertIn('VARIANT_SNAPSHOT IS NULL',repository)
        self.assertIn('FOR UPDATE',repository)
        service=SRC.read_text()
        self.assertIn('_initialize_variants_for_new_attempt(int(quiz_id)',service)
        self.assertIn("question['question_text']=variant['question_text']",service)
        self.assertNotIn("question['expected_value']=variant",service)
        self.assertIn('apply_grading_snapshot', (ROOT/'Backend/quiz/auto_grader.py').read_text())


class DebugTrace(unittest.TestCase):
    def test_python_debug_trace_breakpoints_and_helper_files(self):
        code=pack('python','from helper import square\nn=int(input())\nprint(square(n))\n',
                  {'helper.py':'def square(n):\n return n*n\n'})
        report=worker.run_debug({'language':'python','code':code,'input':'5\n',
                                 'breakpoints':{'main.py':[2],'helper.py':[2]}})
        self.assertEqual(report['status'],'success')
        self.assertEqual(report['stdout'].strip(),'25')
        self.assertTrue(any(e['breakpoint'] and e['file']=='helper.py' and e['line']==2
                            for e in report['trace']))
        self.assertTrue(any(e['file']=='main.py' and e['line']==2 for e in report['trace']))
        self.assertLessEqual(len(report['trace']),80)
        self.assertTrue(all(not e['file'].startswith('<') for e in report['trace']))
        self.assertNotIn('expected_output',json.dumps(report))
        self.assertEqual(worker.grade({'language':'python','code':code,'tests':[
            {'input':'5\n','expected_output':'25\n','weight':1} ]})['passed'],1)

    def test_exception_does_not_hide_execution_steps(self):
        report=worker.run_debug({'language':'python','code':'x=4\nraise ValueError("example")',
                                'input':'','breakpoints':{}})
        self.assertEqual(report['status'],'runtime_error')
        self.assertGreater(len(report['trace']),0)
        self.assertIn('ValueError',report['stderr'])

    def test_debug_rejects_nonpython_and_unsafe_breakpoints(self):
        for payload in [
            {'language':'cpp','code':'int main(){}','input':'','breakpoints':{}},
            {'language':'python','code':'print(1)','input':'','breakpoints':{'../other.py':[1]}},
            {'language':'python','code':'print(1)','input':'','breakpoints':{'main.py':[0]}},
        ]:
            with self.subTest(payload=payload),self.assertRaises(ValueError):
                worker.run_debug(payload)
        from quiz.coding_judge import validate_submission
        with self.assertRaises(CodingConfigurationError):
            run_custom_code('python','print(1)','',debug=True,breakpoints={'../bad.py':[1]})


class FrontendWiring(unittest.TestCase):
    def test_both_coding_views_use_one_tabbed_project_editor(self):
        component=(ROOT/'Frontend/src/components/StudioProjectEditor.vue').read_text()
        for feature in ['role="tablist"','+ File','toggleBreakpoint','Previous line','Next line',"emit('debug',breakpoints)"]:
            self.assertIn(feature,component)
        for path in ('Frontend/src/views/student/QuizAttemptView.vue',
                     'Frontend/src/components/workspace/WorkspaceAssignmentsTab.vue'):
            self.assertIn('StudioProjectEditor', (ROOT/path).read_text())
        self.assertIn('debug:true', (ROOT/'Frontend/src/views/student/QuizAttemptView.vue').read_text())
        self.assertIn('debug:true', (ROOT/'Frontend/src/components/workspace/WorkspaceAssignmentsTab.vue').read_text())



if __name__=='__main__': unittest.main()
