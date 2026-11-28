"""Phase 5: offline coding auto-grading regression. Run inside the trusted
build environment, NOT inside the Django process for untrusted student code.

The worker is invoked directly here only with literal, instructor-authored
sample programs. Docker sandbox effectiveness requires a separate live test.
"""
import importlib.util
import json
from decimal import Decimal
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


worker = load('phase5_worker', ROOT / 'judge' / 'worker.py')
client = load('phase5_client', ROOT / 'coding_judge.py')
CASES = [
    {'input': '4\n', 'expected_output': '16\n', 'weight': 7, 'hidden': True},
    {'input': '5\n', 'expected_output': '25\n', 'weight': 3, 'hidden': False},
]
PYTHON = 'n=int(input())\nprint(n*n)\n'


class AutoGraderPhase5Tests(unittest.TestCase):
    def test_all_nine_languages_pass_graded_and_custom_runs(self):
        samples = {
            'python': PYTHON,
            'c': '#include <stdio.h>\nint main(){int n;scanf("%d",&n);printf("%d\\n",n*n);return 0;}',
            'cpp': '#include <iostream>\nint main(){int n;std::cin>>n;std::cout<<n*n<<"\\n";}',
            'javascript': 'const fs=require("fs");const n=Number(fs.readFileSync(0,"utf8"));console.log(n*n);',
            'java': 'import java.util.*; public class Main {public static void main(String[] z){Scanner s=new Scanner(System.in);int n=s.nextInt();System.out.println(n*n);}}',
            'go': 'package main\nimport "fmt"\nfunc main(){var n int;fmt.Scan(&n);fmt.Println(n*n)}',
            'ruby': 'n=STDIN.read.to_i\nputs n*n',
            'php': '<?php $n=(int)trim(stream_get_contents(STDIN));echo $n*$n,"\\n";',
            'perl': 'my $n = <STDIN>; print $n*$n, "\\n";',
        }
        self.assertEqual(set(samples), set(client.LANGUAGES))
        for lang, source in samples.items():
            with self.subTest(language=lang):
                result = worker.grade({'language': lang, 'code': source, 'tests': CASES})
                self.assertEqual((result['status'], result['passed'], result['passed_weight']),
                                 ('graded', 2, 10), result)
                scratch = worker.run_custom({'language': lang, 'code': source, 'input': '6\n'})
                self.assertEqual((scratch['status'], scratch['stdout'].strip()),
                                 ('success', '36'), scratch)

    def test_partial_credit_is_weighted_and_not_a_correct_answer_leak(self):
        report = worker.grade({'language': 'python', 'code': PYTHON,
            'tests': [CASES[0], {'input': '5\n', 'expected_output': '999\n', 'weight': 3}]})
        self.assertEqual((report['passed_weight'], report['total_weight'], report['passed']), (7, 10, 1))
        self.assertNotIn('expected_output', report)
        self.assertNotIn('input', report)

    def test_syntax_error_vs_compiler_infrastructure_error(self):
        syntax = worker.grade({'language': 'c', 'code': 'int main( {', 'tests': CASES})
        self.assertEqual((syntax['status'], syntax['passed_weight']), ('compile_error', 0))
        with patch.object(worker, '_exec', return_value=(-1, b'', 'time_limit', 'timeout')):
            with self.assertRaisesRegex(RuntimeError, 'compiler failed'):
                worker.grade({'language': 'c', 'code': 'int main(){}', 'tests': CASES})

    def test_custom_runtime_diagnostics_are_visible_without_hidden_tests(self):
        scratch = worker.run_custom({'language': 'python',
            'code': 'raise ValueError("student-owned sample failure")', 'input': ''})
        self.assertEqual(scratch['status'], 'runtime_error')
        self.assertIn('ValueError', scratch['stderr'])
        self.assertNotIn('expected_output', scratch)

    def test_custom_timeout_does_not_hang_indefinitely(self):
        scratch = worker.run_custom({'language': 'python',
            'code': 'import time\ntime.sleep(5)', 'input': ''})
        self.assertEqual(scratch['status'], 'time_limit')

    def test_validate_test_case_schema_and_limits(self):
        with self.assertRaises(ValueError):
            worker.grade({'language': 'python', 'code': PYTHON,
                'tests': [{'input': '', 'expected_output': '', 'weight': True}]})
        with self.assertRaises(ValueError):
            worker.grade({'language': 'python', 'code': PYTHON,
                'tests': [{'input': 'x'*5000, 'expected_output': '', 'weight': 1}]})

    def _evaluate_report(self, report, max_marks=Decimal('10')):
        fake_django = types.ModuleType('django')
        fake_conf = types.ModuleType('django.conf')
        fake_conf.settings = types.SimpleNamespace(QUIZ_JUDGE_ENABLED=True,
            QUIZ_JUDGE_IMAGE='edusphere-quiz-judge:1')
        done = types.SimpleNamespace(returncode=0, stdout=json.dumps(report))
        with patch.dict(sys.modules, {'django':fake_django, 'django.conf':fake_conf}), \
                patch.object(client.shutil, 'which', return_value='/usr/bin/docker'), \
                patch.object(client.subprocess, 'run', return_value=done):
            return client.evaluate_code(json.dumps({'languages':['python'],'tests':CASES}),
                json.dumps({'language':'python','code':PYTHON}), max_marks)

    def test_final_award_math_and_consistency_rejection(self):
        base = {'status':'graded','passed_weight':7,'total_weight':10,'passed':1,'total':2}
        score, all_pass, summary = self._evaluate_report(base)
        self.assertEqual(score, Decimal('7.00'))
        self.assertFalse(all_pass)
        self.assertEqual(summary, 'Passed 1/2 test cases.')
        for bad in [
            {**base, 'passed':0},
            {**base, 'passed':2},
            {**base, 'status':'compile_error'},
            {**base, 'total_weight':20},
        ]:
            with self.subTest(report=bad), self.assertRaises(client.JudgeUnavailable):
                self._evaluate_report(bad)
        for bad_score in ['NaN', 'Infinity', '-1']:
            with self.subTest(max_marks=bad_score), self.assertRaises(client.CodingConfigurationError):
                self._evaluate_report(base, bad_score)


if __name__ == '__main__':
    unittest.main()
