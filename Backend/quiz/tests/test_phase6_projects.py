"""Local trusted-source regression. Docker isolation must be tested in staging."""
from pathlib import Path
import importlib.util
import json
import sys
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('phase6_worker',ROOT/'judge/worker.py')
worker=importlib.util.module_from_spec(spec); spec.loader.exec_module(worker)
from quiz.project_bundle import pack, unpack
from quiz.coding_judge import validate_submission, CodingConfigurationError

TESTS=[{'input':'4\n','expected_output':'16\n','weight':3},
       {'input':'5\n','expected_output':'25\n','weight':7}]

class ProjectTests(unittest.TestCase):
    def test_legacy_single_file_unchanged(self):
        self.assertEqual(unpack('python','print(42)'), {'main':'print(42)','files':{}})

    def test_python_multi_file_custom_and_grade(self):
        code=pack('python','from helper import square\nn=int(input())\nprint(square(n))\n',
                  {'helper.py':'def square(n):\n    return n*n\n'})
        self.assertEqual(worker.run_custom({'language':'python','code':code,'input':'6\n'})['stdout'].strip(),'36')
        result=worker.grade({'language':'python','code':code,'tests':TESTS})
        self.assertEqual((result['status'],result['passed_weight']),('graded',10))
        self.assertNotIn('helper',json.dumps(result))

    def test_javascript_multi_file(self):
        if not __import__('shutil').which('node'):
            self.skipTest('Node.js unavailable locally')
        code=pack('javascript','const f=require("./helper");const n=Number(require("fs").readFileSync(0,"utf8"));console.log(f.square(n));',
                  {'helper.js':'exports.square=(n)=>n*n;'})
        self.assertEqual(worker.grade({'language':'javascript','code':code,'tests':TESTS})['passed'],2)

    def test_compiled_and_script_language_helper_projects(self):
        import shutil
        samples={
          'c': ('#include <stdio.h>\nint square(int);int main(){int n;scanf("%d",&n);printf("%d\\n",square(n));}', {'helper.c':'int square(int n){return n*n;}'}),
          'cpp': ('#include <iostream>\nint square(int);int main(){int n;std::cin>>n;std::cout<<square(n)<<"\\n";}', {'helper.cpp':'int square(int n){return n*n;}'}),
          'java': ('import java.util.*;public class Main{public static void main(String[]a){int n=new Scanner(System.in).nextInt();System.out.println(Helper.square(n));}}', {'Helper.java':'class Helper{static int square(int n){return n*n;}}'}),
          'go': ('package main\nimport "fmt"\nfunc main(){var n int;fmt.Scan(&n);fmt.Println(square(n))}', {'helper.go':'package main\nfunc square(n int)int{return n*n}'}),
          'ruby': ('require_relative "helper"\nn=STDIN.read.to_i\nputs square(n)', {'helper.rb':'def square(n)\n n*n\nend'}),
          'php': ('<?php require __DIR__."/helper.php"; $n=(int)trim(stream_get_contents(STDIN));echo square($n),"\\n";', {'helper.php':'<?php function square($n){return $n*$n;}'}),
          'perl': ('require "./helper.pl";my $n=<STDIN>;print square($n),"\\n";', {'helper.pl':'sub square { my ($n)=@_; return $n*$n;} 1;'}),
        }
        binaries={'c':'gcc','cpp':'g++','java':'javac','go':'go','ruby':'ruby','php':'php','perl':'perl'}
        for language,(main,helpers) in samples.items():
            if not shutil.which(binaries[language]):
                continue  # Some CI environments have no local language runtime; Docker smoke covers them.
            with self.subTest(language=language):
                result=worker.grade({'language':language,'code':pack(language,main,helpers),'tests':TESTS})
                self.assertEqual((result['status'],result['passed']),('graded',2),result)

    def test_wrong_answer_partial_credit_with_multifile(self):
        code=pack('python','from helper import square\nprint(square(int(input())))',{'helper.py':'def square(n): return n*n if n==4 else 0'})
        report=worker.grade({'language':'python','code':code,'tests':TESTS})
        self.assertEqual((report['passed_weight'],report['total_weight']),(3,10))

    def test_path_traversal_and_special_names_blocked(self):
        for name in ('../secret.py','/tmp/evil.py','foo/bar.py','main.py','helper.txt','.bashrc','evil.py;id','a\\\\b.py'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                pack('python','print(1)',{name:'print(2)'})
        with self.assertRaises(ValueError):
            pack('python','print(1)',{f'h{i}.py':'x' for i in range(6)})
        with self.assertRaises(ValueError):
            pack('python','print(1)',{'helper.py':'x'*12001})
        with self.assertRaises(ValueError):
            unpack('python','EDUSPHERE_PROJECT_V1\n{"main":"x","files":{},"evil":"abc"}')

    def test_backend_rejects_invalid_project_before_judge(self):
        with self.assertRaises(CodingConfigurationError):
            validate_submission({'language':'python','code': 'EDUSPHERE_PROJECT_V1\n{"main":"a","files":{"../x.py":"bad"}}'}, ['python'])
        valid=pack('python','print(1)',{'maths.py':'VALUE=1'})
        self.assertEqual(validate_submission({'language':'python','code':valid},['python'])['code'],valid)

if __name__=='__main__': unittest.main()
