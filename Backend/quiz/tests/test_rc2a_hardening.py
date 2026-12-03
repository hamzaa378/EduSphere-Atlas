"""RC2-A local regression fixtures. Never execute student-supplied code."""
import json, os, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from quiz.bounded_transport import bounded_run, CaptureLimit
from quiz import coding_judge as j
from quiz.structured_assessment import prepare_answer, canonical
from quiz.project_bundle import unpack
from quiz.verdict_history import evidence_payload
from quiz.config_readiness import describe


def run_transport(code, *, response=128, timeout=2, inp=''):
    return bounded_run([sys.executable,'-c',code],input=inp,encoding='utf-8',errors='strict',capture_output=True,timeout=timeout,check=False,max_response=response)


def fixture(mode='python_function'):
    if mode=='sqlite_select':
        return {'assessment_mode':mode,'languages':['python'],'tests':[{'input':'{"tables":[{"name":"items","columns":["id"],"rows":[[1],[2]]}]}','expected_output':'[[2]]'}]}
    return {'assessment_mode':mode,'languages':['ruby' if mode=='ruby_function' else 'python'],'function_signature':{'name':'twice','parameters':['n']},'tests':[{'input':'[2]','expected_output':'4'}]}


def fixed_run(config,source):
    config=j.validate_config(config);lang=config['languages'][0];project=unpack(lang,prepare_answer(config,{'language':lang,'code':source})['code'])
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp);name='main.rb' if lang=='ruby' else 'main.py'
        (path/name).write_text(project['main'],encoding='utf-8')
        for n,text in project['files'].items():(path/n).write_text(text,encoding='utf-8')
        cmd=['ruby','--disable-gems',str(path/name)] if lang=='ruby' else [sys.executable,str(path/name)]
        return subprocess.run(cmd,input=config['tests'][0]['input'],encoding='utf-8',capture_output=True,timeout=5,cwd=tmp)


class Streaming(unittest.TestCase):
    def test_unicode_roundtrip(self):
        self.assertEqual(run_transport('import sys;sys.stdout.buffer.write(sys.stdin.buffer.read())',inp='é🙂').stdout,'é🙂')
    def test_exact_byte_bound(self):
        # Emit literal wire bytes, not platform-dependent text-mode newlines.
        for ending in (b'\n',b'\r\n'):
            with self.subTest(ending=ending):
                payload=b'x'*(128-len(ending))+ending
                code=f'import sys;sys.stdout.buffer.write({payload!r})'
                self.assertEqual(run_transport(code).stdout.encode(),payload)
                with self.assertRaises(CaptureLimit):
                    run_transport(f'import sys;sys.stdout.buffer.write({(payload+b"x")!r})')
    def test_stdout_overflow(self):
        with self.assertRaises(CaptureLimit):run_transport('import sys;sys.stdout.write("x"*1000000)')
    def test_stderr_overflow(self):
        with self.assertRaises(CaptureLimit):run_transport('import sys;sys.stderr.write("x"*1000000)')
    def test_concurrent_pipe_draining(self):
        for ending in (b'\n',b'\r\n'):
            with self.subTest(ending=ending):
                payload=b'y'*(100-len(ending))+ending
                code=f'import sys;sys.stderr.buffer.write(b"x"*64000);sys.stdout.buffer.write({payload!r});sys.stdin.buffer.read()'
                r=run_transport(code,inp='a'*100000)
                self.assertEqual(r.stdout.encode(),payload)
                self.assertEqual(r.stderr,'x'*64000)
    def test_timeout(self):
        with self.assertRaises(subprocess.TimeoutExpired):run_transport('import time;time.sleep(2)',timeout=.1)
    def test_invalid_utf8(self):
        with self.assertRaises(UnicodeDecodeError):run_transport('import sys;sys.stdout.buffer.write(bytes([255]))')
    def test_host_failure_is_retryable(self):
        with patch.object(j,'bounded_run',side_effect=CaptureLimit('bound')),patch.object(j,'_cleanup_container') as cleanup:
            with self.assertRaises(j.JudgeUnavailable):j._run_sandbox_unlimited('trusted:3',False,{},1,max_response=128)
            cleanup.assert_called_once()


class Structured(unittest.TestCase):
    def test_python_return(self):
        result=fixed_run(fixture(),'def twice(n):\n return n*2');self.assertEqual((result.returncode,result.stdout.strip()),(0,'4'))
    def test_python_rebound_function_rejected(self):
        result=fixed_run(fixture(),'def twice(n): return n*2\ntwice = abs');self.assertNotEqual(result.returncode,0)
    def test_python_oversized_return(self):
        result=fixed_run(fixture(),'def twice(n): return "x"*9000');self.assertNotEqual(result.returncode,0)
    def test_sql_declared_columns_only(self):
        self.assertNotEqual(fixed_run(fixture('sqlite_select'),'SELECT rowid FROM items').returncode,0)
    def test_sql_count_star(self):
        self.assertEqual(fixed_run(fixture('sqlite_select'),'SELECT count(*) FROM items').stdout.strip(),'[[2]]')
    def test_sql_schema_read_denied(self):
        self.assertNotEqual(fixed_run(fixture('sqlite_select'),'SELECT name FROM sqlite_master').returncode,0)
    def test_sql_result_byte_cap(self):
        c=fixture('sqlite_select');c['tests'][0]['input']=json.dumps({'tables':[{'name':'items','columns':['id','value'],'rows':[[1,'x'*1000],[2,'y'*1000]]}]})
        self.assertNotEqual(fixed_run(c,'SELECT a.value,b.value,a.value,b.value,a.value FROM items a,items b').returncode,0)
    def test_ruby_prepare(self):
        c=j.validate_config(fixture('ruby_function'));answer=prepare_answer(c,{'language':'ruby','code':'def twice(n)\n n*2\nend'});self.assertEqual(answer['language'],'ruby');self.assertIn('student_solution.rb',unpack('ruby',answer['code'])['files'])
    def test_ruby_wrong_carrier(self):
        c=fixture('ruby_function');c['languages']=['python'];self.assertRaises(j.CodingConfigurationError,j.validate_config,c)
    def test_ruby_reserved_parameter(self):
        c=fixture('ruby_function');c['function_signature']['parameters']=['end'];self.assertRaises(j.CodingConfigurationError,j.validate_config,c)
    def test_structured_output_canonicalized(self):
        tests=j.validate_config({**fixture(),'tests':[{'input':'[2]','expected_output':'{"a":2,"z":1}'}]})['tests']
        with patch.object(j,'_run_sandbox',return_value={'status':'success','stdout':'{"z":1, "a":2}','stderr':'','exit_code':0}):
            self.assertEqual(j._isolated_grade('trusted',False,{'language':'python','code':'fixed'},tests,structured=True)['outcomes'],['pass'])
    def test_structured_duplicate_output_rejected(self):
        with patch.object(j,'_run_sandbox',return_value={'status':'success','stdout':'{"a":2,"a":2}','stderr':'','exit_code':0}):
            self.assertEqual(j._isolated_grade('trusted',False,{'language':'python','code':'fixed'},j.validate_config(fixture())['tests'],structured=True)['outcomes'],['wrong_output'])
    def test_duplicate_stored_config_rejected(self):
        with self.assertRaises(j.CodingConfigurationError):j.parse_config('{"languages":["python"],"languages":["ruby"],"tests":[]}')


class HistoryAndReadiness(unittest.TestCase):
    def details(self):return [{'case_number':1,'hidden':True,'weight':4,'outcome':'pass','earned_weight':4}]
    def test_private_evidence_has_no_keys(self):
        data=evidence_payload('assignment',{'assignment_id':4,'student_id':7,'version':1},'SECRET ANSWER',self.details())
        self.assertNotIn('SECRET',data);self.assertEqual(json.loads(data)['cases'],[[1,1,4,0]])
    def test_evidence_rejects_inconsistent_weight(self):
        rows=self.details();rows[0]['earned_weight']=0
        with self.assertRaises(ValueError):evidence_payload('quiz',{'attempt_id':1,'question_id':2,'grading_id':3},'fixture',rows)
    def test_evidence_rejects_injected_raw_output(self):
        rows=self.details();rows[0]['stdout']='hidden'
        with self.assertRaises(ValueError):evidence_payload('quiz',{'attempt_id':1,'question_id':2,'grading_id':3},'fixture',rows)
    def test_maximum_evidence_fits(self):
        rows=[{'case_number':i,'hidden':True,'weight':100,'outcome':'compile_error','earned_weight':0} for i in range(1,21)]
        payload=evidence_payload('assignment',dict(assignment_id=2147483647,student_id=2147483647,version=2147483647),'fixture',rows)
        self.assertLessEqual(len(payload.encode()),1000)
    def test_readiness_private_case_conflict(self):
        config=j.validate_config({'languages':['python'],'tests':[{'input':'secret','expected_output':'1'},{'input':'secret','expected_output':'2'}]})
        report=describe(config);self.assertEqual(report['conflicting_exact_case_groups'],[[1,2]]);self.assertNotIn('secret',json.dumps(report))
    def test_history_opt_in(self):
        from quiz.verdict_history import enabled
        with patch.dict(os.environ,{'QUIZ_JUDGE_PRIVATE_VERDICT_HISTORY':'false'}):self.assertFalse(enabled())
        with patch.dict(os.environ,{'QUIZ_JUDGE_PRIVATE_VERDICT_HISTORY':'true'}):self.assertTrue(enabled())

if __name__=='__main__':unittest.main()
