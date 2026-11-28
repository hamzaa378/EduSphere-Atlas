"""Run with: python -m unittest discover -s Backend/quiz/tests -p 'test_*.py'"""
import importlib.util
import json
from pathlib import Path
from unittest import TestCase, main
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent

def import_file(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

judge = import_file('edusphere_coding_judge_test', ROOT/'coding_judge.py')
worker = import_file('edusphere_coding_worker_test', ROOT/'judge'/'worker.py')
TESTS = [{'input': '4\n', 'expected_output': '16\n', 'weight': 2, 'hidden': True},
         {'input': '5\n', 'expected_output': '25\n', 'weight': 1, 'hidden': False}]

class CodingJudgeTests(TestCase):
    def test_language_selection_and_case_validation(self):
        spec = judge.validate_config({'languages':['cpp', 'python', 'c'], 'tests': TESTS})
        self.assertEqual(spec['languages'], ['python','c','cpp'])
        with self.assertRaises(judge.CodingConfigurationError):
            judge.validate_config({'languages':['python','bash'], 'tests': TESTS})
        with self.assertRaises(judge.CodingConfigurationError):
            judge.validate_config({'languages':['c'], 'tests': []})

    def test_submission_validation(self):
        self.assertEqual(judge.validate_submission({'language':'cpp','code':'int main(){}'}, ['cpp'])['language'], 'cpp')
        with self.assertRaises(judge.CodingConfigurationError):
            judge.validate_submission({'language':'python', 'code':'abc'}, ['c'])
        with self.assertRaises(judge.CodingConfigurationError):
            judge.validate_submission({'language':'cpp','code':'X'*40001}, ['cpp'])

    def test_weighted_grade_in_fake_isolated_judge(self):
        import sys, types
        fake_django = types.ModuleType('django'); fake_conf=types.ModuleType('django.conf')
        fake_conf.settings=types.SimpleNamespace(QUIZ_JUDGE_ENABLED=True, QUIZ_JUDGE_IMAGE='edusphere-quiz-judge:1')
        config=json.dumps({'languages':['python','c','cpp'],'tests':TESTS})
        outcome=json.dumps({'status':'graded','passed_weight':2,'total_weight':3,'passed':1,'total':2})
        proc=types.SimpleNamespace(returncode=0, stdout=outcome)
        with patch.dict(sys.modules,{'django':fake_django,'django.conf':fake_conf}),patch.object(judge.shutil,'which',return_value='/usr/bin/docker'),patch.object(judge.subprocess,'run',return_value=proc) as runner:
            marks,correct,note=judge.evaluate_code(config,json.dumps({'language':'cpp','code':'int main(){}'}),10)
        self.assertEqual(str(marks),'6.67')
        self.assertFalse(correct)
        self.assertIn('1/2',note)
        args=runner.call_args.args[0]
        self.assertIn('--network=none',args)
        self.assertIn('--read-only',args)
        self.assertIn('--cap-drop=ALL',args)

    def test_no_docker_returns_retryable(self):
        with self.assertRaises(judge.JudgeUnavailable):
            judge.evaluate_code(json.dumps({'languages':['c'],'tests':TESTS}),json.dumps({'language':'c','code':'int main(){}'}),10)

class WorkerTests(TestCase):
    def test_trusted_python_c_cpp_programs(self):
        programs={
          'python':'n=int(input())\nprint(n*n)\n',
          'c':'#include <stdio.h>\nint main(){int n;scanf("%d",&n);printf("%d\\n",n*n);return 0;}\n',
          'cpp':'#include <iostream>\nint main(){int n;std::cin>>n;std::cout<<n*n<<"\\n";}\n',
        }
        for lang,src in programs.items():
            with self.subTest(language=lang):
                result=worker.grade({'language':lang,'code':src,'tests':TESTS})
                self.assertEqual(result['status'],'graded')
                self.assertEqual(result['passed'],2)
                self.assertEqual(result['passed_weight'],3)

    def test_javascript_and_java_weighted_grading(self):
        programs={
            'javascript': 'const fs=require("fs");const n=Number(fs.readFileSync(0,"utf8"));console.log(n*n);',
            'java': 'import java.util.*; public class Main { public static void main(String[] args) { Scanner s=new Scanner(System.in); int n=s.nextInt(); System.out.println(n*n); } }',
        }
        for language,code in programs.items():
            with self.subTest(language=language):
                report=worker.grade({'language':language,'code':code,'tests':TESTS})
                self.assertEqual(report['passed'],2)
                scratch=worker.run_custom({'language':language,'code':code,'input':'7\n'})
                self.assertEqual((scratch['status'],scratch['stdout'].strip()),('success','49'))

    def test_go_ruby_php_weighted_grading_and_custom_input(self):
        # Trusted, fixed sample programs; this tests worker behavior locally,
        # not the Docker image or sandbox's isolation guarantees.
        programs={
            'go': 'package main\nimport "fmt"\nfunc main(){var n int; fmt.Scan(&n);fmt.Println(n*n)}',
            'ruby': 'n=STDIN.read.to_i\nputs n*n\n',
            'php': '<?php $n=(int)trim(stream_get_contents(STDIN)); echo $n*$n, "\\n"; ?>',
        }
        for language,code in programs.items():
            with self.subTest(language=language):
                report=worker.grade({'language':language,'code':code,'tests':TESTS})
                self.assertEqual(report['status'],'graded')
                self.assertEqual((report['passed'],report['passed_weight']),(2,3))
                scratch=worker.run_custom({'language':language,'code':code,'input':'7\n'})
                self.assertEqual((scratch['status'],scratch['stdout'].strip()),('success','49'))

    def test_compilation_error_not_infrastructure_error(self):
        result=worker.grade({'language':'c','code':'int main( {','tests':TESTS})
        self.assertEqual(result['status'],'compile_error')

if __name__ == '__main__':
    main()

class StudentMetadataPrivacyTests(TestCase):
    def test_hidden_case_values_not_returned_to_student(self):
        import sys, types
        db=types.ModuleType('database')
        query=types.ModuleType('database.query')
        schema=types.ModuleType('database.schema')
        query.fetch_one=lambda *a,**k: None
        query.fetch_all=lambda *a,**k: [{'question_id':71,'coding_config':json.dumps({
            'languages':['python','c','cpp'],
            'tests':[
                {'input':'1', 'expected_output':'2', 'hidden':False},
                {'input':'SECRET_INPUT_456','expected_output':'SECRET_OUTPUT_999','hidden':True},
            ]
        })}]
        query.execute=lambda *a,**k: None
        schema.object_name=lambda name:name
        with patch.dict(sys.modules,{'database':db,'database.query':query,'database.schema':schema}):
            repo=import_file('edusphere_coding_repository_test', ROOT/'repository.py')
            result=repo.get_student_coding_metadata([71])
        encoded=json.dumps(result)
        self.assertIn('python',encoded)
        self.assertIn('"input": "1"',encoded)
        self.assertNotIn('SECRET_INPUT_456',encoded)
        self.assertNotIn('SECRET_OUTPUT_999',encoded)
