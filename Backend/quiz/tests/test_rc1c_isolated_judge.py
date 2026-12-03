"""RC1-C: offline host validation; no Docker or Oracle calls."""
import json
import subprocess
import sys
import types
import unittest
from decimal import Decimal
from unittest.mock import patch
from quiz import coding_judge as j


def case(expected='42', **kw):
    return {'input': '', 'expected_output': expected, 'weight': 1, **kw}


def result(status='success', output='42', exit_code=0, **kw):
    return types.SimpleNamespace(returncode=0, stdout=json.dumps(
        dict(status=status, stdout=output, stderr='', exit_code=exit_code, **kw)))


class IsolatedJudge(unittest.TestCase):
    def setUp(self):
        self.settings = types.SimpleNamespace(QUIZ_JUDGE_ENABLED=True,
            QUIZ_JUDGE_IMAGE='trusted:3', QUIZ_JUDGE_ISOLATED_CASES=True)
        conf = types.ModuleType('django.conf'); conf.settings = self.settings
        self.addCleanup(patch.stopall)
        patch.dict(sys.modules, {'django': types.ModuleType('django'), 'django.conf': conf}).start()
        patch.object(j.shutil, 'which', return_value='docker').start()
        self.runner = patch.object(j, 'bounded_run').start();patch.object(j.subprocess,'run',self.runner).start()

    def grade(self, cases, diagnostics=None):
        return j.evaluate_code(json.dumps({'languages':['python'], 'tests':cases}),
            json.dumps({'language':'python','code':'print(42)'}), 10,
            instructor_diagnostics=diagnostics)

    def test_host_only_keys_and_new_container_per_case(self):
        self.runner.side_effect = [result(), result(output='wrong')]
        diagnostics = []
        score, correct, note = self.grade([case(weight=3, input='a'), case('PRIVATE_KEY', weight=7, input='b')], diagnostics)
        self.assertEqual((score, correct), (Decimal('3.00'), False))
        self.assertNotIn('PRIVATE_KEY', note)
        self.assertEqual([d['outcome'] for d in diagnostics], ['pass','wrong_output'])
        calls = self.runner.call_args_list
        names = []
        for call, inp in zip(calls, ('a','b')):
            payload = json.loads(call.kwargs['input'])
            self.assertEqual(payload, {'mode':'custom','language':'python','code':'print(42)','input':inp})
            argv = call.args[0]; names.append(argv[argv.index('--name')+1])
            for flag in ('--rm','--network=none','--read-only','--cap-drop=ALL','--pull=never','--user=10001:10001','--pids-limit=64'):
                self.assertIn(flag, argv)
            for flag in ('--privileged','-v','--mount'):
                self.assertNotIn(flag, argv)
            self.assertEqual(call.kwargs['encoding'], 'utf-8')
        self.assertEqual(len(set(names)), 2)

    def test_alternatives(self):
        self.runner.return_value = result(output='b a\n')
        self.assertEqual(self.grade([case('a b', accepted_outputs=['b a'], comparison='tokens')])[0], Decimal('10.00'))

    def test_numeric_and_unordered(self):
        self.runner.side_effect = [result(output='3.141592'), result(output='2 1 2')]
        self.assertTrue(self.grade([case('3.141593', comparison='numeric'), case('1 2 2', comparison='unordered_tokens')])[1])

    def test_exact_whitespace(self):
        self.runner.return_value = result(output='42 \n')
        self.assertEqual(self.grade([case()])[0], 0)

    def test_exact_line_endings(self):
        self.runner.return_value = result(output='a\r\nb\n')
        self.assertTrue(self.grade([case('a\nb')])[1])

    def test_compile_error(self):
        self.runner.return_value = result('compile_error','',1)
        diagnostics = []
        marks, correct, note = self.grade([case(),case()], diagnostics)
        self.assertEqual((marks,correct), (0,False)); self.assertTrue(note.startswith('Compilation failed'))
        self.assertEqual(self.runner.call_count,1)
        self.assertEqual([x['outcome'] for x in diagnostics], ['compile_error']*2)

    def test_later_compile_failure_is_infrastructure_failure(self):
        self.runner.side_effect = [result(),result('compile_error','',1)]
        diagnostics = [{'old':True}]
        with self.assertRaises(j.JudgeUnavailable): self.grade([case(),case()],diagnostics)
        self.assertEqual(diagnostics,[])

    def test_runtime_timeout_and_output_limits(self):
        self.runner.side_effect = [result('runtime_error','42',1), result('time_limit','',-1), result('output_limit','42',0)]
        diagnostics = []
        self.assertEqual(self.grade([case(),case(),case()],diagnostics)[0], 0)
        self.assertEqual([d['outcome'] for d in diagnostics], ['runtime_error','time_limit','output_limit'])

    def test_execution_error_is_not_zero_grade(self):
        self.runner.return_value = result('execution_error','',-1)
        with self.assertRaises(j.JudgeUnavailable): self.grade([case()])

    def test_inconsistent_exit_codes_rejected(self):
        for r in (result(exit_code=True),result(exit_code=1),result('runtime_error','',0),result('compile_error','unexpected',1),result(exit_code=None)):
            self.runner.return_value = r
            with self.subTest(r=r),self.assertRaises(j.JudgeUnavailable): self.grade([case()])

    def test_deadline_prevents_further_dispatch(self):
        self.runner.return_value = result()
        with patch.object(j.time,'monotonic',side_effect=[0,1,91]):
            with self.assertRaises(j.JudgeUnavailable): self.grade([case(),case()])
        self.assertEqual(self.runner.call_count,1)
        self.assertEqual(self.runner.call_args.kwargs['timeout'],89)

    def test_timeout_cleanup_and_no_fallback(self):
        self.runner.side_effect = [subprocess.TimeoutExpired('docker',90),types.SimpleNamespace(returncode=0)]
        with self.assertRaises(j.JudgeUnavailable): self.grade([case(),case()])
        first, cleanup = self.runner.call_args_list
        self.assertEqual(cleanup.args[0],['docker','rm','-f',first.args[0][first.args[0].index('--name')+1]])

    def test_unicode_encoding_and_input_limit(self):
        self.runner.return_value = result(output='é')
        self.assertTrue(self.grade([case('é',input='é'*2048)])[1])
        self.assertEqual(self.runner.call_args.kwargs['encoding'],'utf-8')
        self.runner.reset_mock()
        with self.assertRaises(j.CodingConfigurationError): self.grade([case(input='é'*2049)])
        self.runner.assert_not_called()

    def test_invalid_unicode(self):
        for kw in ({'input':'\ud800'},{'expected_output':'\ud800'},{'accepted_outputs':['\ud800']}):
            with self.subTest(kw=kw),self.assertRaises(j.CodingConfigurationError): self.grade([{**case(), **kw}])
        with self.assertRaises(j.CodingConfigurationError): j.run_custom_code('python','print(1)','\ud800')
        self.runner.assert_not_called()

    def test_duplicate_json_and_nonfinite_rejected(self):
        for raw in ('{"status":"success","status":"runtime_error","stdout":"42","stderr":"","exit_code":0}', '{"status":"success","stdout":"42","stderr":"","exit_code":NaN}'):
            self.runner.return_value = types.SimpleNamespace(returncode=0,stdout=raw)
            with self.assertRaises(j.JudgeUnavailable): self.grade([case()])

    def test_invalid_utf8_transport(self):
        self.runner.side_effect = [UnicodeDecodeError('utf-8',b'\xff',0,1,'bad'),types.SimpleNamespace(returncode=0)]
        with self.assertRaises(j.JudgeUnavailable): self.grade([case()])
        self.assertEqual(self.runner.call_count,2)

    def test_legacy_impossible_weight(self):
        self.settings.QUIZ_JUDGE_ISOLATED_CASES=False
        self.runner.return_value=types.SimpleNamespace(returncode=0,stdout=json.dumps(dict(status='graded',passed=1,total=2,passed_weight=5,total_weight=10)))
        with self.assertRaises(j.JudgeUnavailable): self.grade([case(weight=3),case(weight=7)])

    def test_legacy_valid_weight(self):
        self.settings.QUIZ_JUDGE_ISOLATED_CASES=False
        self.runner.return_value=types.SimpleNamespace(returncode=0,stdout=json.dumps(dict(status='graded',passed=1,total=2,passed_weight=7,total_weight=10)))
        self.assertEqual(self.grade([case(weight=3),case(weight=7)])[0],Decimal('7.00'))

    def test_disabled_isolation_preserves_worker_protocol(self):
        self.settings.QUIZ_JUDGE_ISOLATED_CASES=False
        self.runner.return_value=types.SimpleNamespace(returncode=0,stdout=json.dumps(dict(status='graded',comparison_protocol=3,outcomes=['pass'],passed=1,total=1,passed_weight=1,total_weight=1)))
        self.assertTrue(self.grade([case()])[1]);self.assertIn('tests',json.loads(self.runner.call_args.kwargs['input']))

    def test_all_catalog_languages_validate(self):
        from quiz.project_bundle import EXTENSIONS, MAIN_FILES
        self.assertEqual(set(EXTENSIONS), set(j.LANGUAGES))
        self.assertEqual(set(MAIN_FILES), set(j.LANGUAGES))
        for lang in j.LANGUAGES:
            with self.subTest(lang=lang):
                self.assertEqual(j.validate_submission({'language':lang,'code':'sample'},[lang])['language'],lang)

    def test_typescript_multifile_bundle(self):
        from quiz.project_bundle import pack
        code=pack('typescript','import { twice } from "./helper"; console.log(twice(2));',{'helper.ts':'export const twice=(n:number)=>2*n;'})
        self.assertEqual(j.validate_submission({'language':'typescript','code':code},['typescript'])['code'],code)
        with self.assertRaises(ValueError): pack('typescript','sample',{'main.ts':'duplicate'})

    def test_host_and_worker_project_validators_identical(self):
        from pathlib import Path
        from quiz import project_bundle
        host=Path(project_bundle.__file__)
        self.assertEqual(host.read_bytes(),(host.parent/'judge'/'project_bundle.py').read_bytes())

    def test_data_science_profile_retains_limits(self):
        self.settings.QUIZ_JUDGE_DATA_SCIENCE_ENABLED=True;self.settings.QUIZ_JUDGE_DATA_SCIENCE_IMAGE='trusted:ds';self.settings.QUIZ_JUDGE_ISOLATED_DATA_SCIENCE_CASES=True
        self.runner.return_value=result()
        self.assertTrue(self.grade([case()])[1]);argv=self.runner.call_args.args[0]
        self.assertEqual(argv[-1],'trusted:ds');self.assertIn('--memory=2048m',argv)


if __name__ == '__main__': unittest.main()
