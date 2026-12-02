import json
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
from quiz import coding_judge as j
from quiz.structured_assessment import prepare_answer
from quiz.project_bundle import unpack
from quiz.verdict_summary import read_verdict_counts, attach_verdict_counts, merge_review_note
from core import judge_capacity as cap


def function_config(**extra):
    return {'assessment_mode':'python_function','function_signature':{'name':'twice','parameters':['n']},'languages':['python'],'tests':[{'input':'[2]','expected_output':'4','hidden':True}],**extra}


def sql_config(**extra):
    return {'assessment_mode':'sqlite_select','languages':['python'],'tests':[{'input':json.dumps({'tables':[{'name':'items','columns':['id','qty'],'rows':[[1,3],[2,5]]}]}),'expected_output':'[[8]]'}],**extra}


def run_fixed_fixture(config,source):
    clean=j.validate_config(config)
    project=unpack('python',prepare_answer(clean,{'language':'python','code':source})['code'])
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp);(path/'main.py').write_text(project['main'],encoding='utf-8')
        for name,text in project['files'].items(): (path/name).write_text(text,encoding='utf-8')
        return subprocess.run([sys.executable,str(path/'main.py')],input=clean['tests'][0]['input'],encoding='utf-8',capture_output=True,timeout=5,cwd=tmp)


class Structured(unittest.TestCase):
    def test_function(self):
        r=run_fixed_fixture(function_config(),'def twice(n):\n return n*2')
        self.assertEqual((r.returncode,r.stdout.strip()),(0,'4'))
    def test_function_return_not_print(self):
        r=run_fixed_fixture(function_config(),'def twice(n):\n print(4)\n return 7')
        self.assertEqual((r.returncode,r.stdout.strip()),(0,'7'))
    def test_invalid_signatures(self):
        for code in ('print(4)','def twice(x): return x*2','def twice(n=2): return n*2','def twice(*n): return 4','async def twice(n): return 4','@staticmethod\ndef twice(n): return 4'):
            with self.subTest(code=code),self.assertRaises(ValueError): prepare_answer(j.validate_config(function_config()),{'language':'python','code':code})
    def test_sql_aggregate(self):
        r=run_fixed_fixture(sql_config(),'SELECT SUM(qty) FROM items');self.assertEqual((r.returncode,r.stdout.strip()),(0,'[[8]]'))
    def test_sql_count_star(self):
        r=run_fixed_fixture(sql_config(),'SELECT count(*) FROM items');self.assertEqual((r.returncode,r.stdout.strip()),(0,'[[2]]'))
    def test_sql_order(self):
        r=run_fixed_fixture(sql_config(),'SELECT id FROM items ORDER BY id DESC');self.assertEqual((r.returncode,r.stdout.strip()),(0,'[[2],[1]]'))
    def test_sql_write_and_nonquery_rejected(self):
        for source in ('UPDATE items SET qty=9','CREATE TABLE other(id)','PRAGMA user_version','SELECT id FROM items; SELECT qty FROM items','SELECT name FROM sqlite_master'):
            with self.subTest(source=source): self.assertNotEqual(run_fixed_fixture(sql_config(),source).returncode,0)
    def test_invalid_config(self):
        for data in (function_config(languages=['c']),function_config(tests=[{'input':'{}','expected_output':'4'}]),function_config(tests=[{'input':'[NaN]','expected_output':'4'}]),function_config(tests=[{'input':'[2]','expected_output':'4','comparison':'numeric'}]),sql_config(tests=[{'input':'{"tables":[]}','expected_output':'[]'}])):
            with self.subTest(data=data),self.assertRaises(j.CodingConfigurationError):j.validate_config(data)
    def test_canonical_json(self):
        clean=j.validate_config(function_config(tests=[{'input':'[ {"z": 2, "a": 1} ]','expected_output':'{"b":1,"a":2}'}]));self.assertEqual(clean['tests'][0]['expected_output'],'{"a":2,"b":1}')
    def test_no_answer_key_in_harness(self):
        clean=j.validate_config(function_config(tests=[{'input':'[2]','expected_output':'"PRIVATE_EXPECTED"'}]));answer=prepare_answer(clean,{'language':'python','code':'def twice(n):return n*2'});self.assertNotIn('PRIVATE_EXPECTED',answer['code'])
    def test_legacy_config_unchanged(self):
        self.assertNotIn('assessment_mode',j.validate_config({'languages':['python'],'tests':[{'input':'2','expected_output':'4'}]}))
    def test_verdict_note_roundtrip(self):
        note=attach_verdict_counts('Safe note.', ['pass','wrong_output','time_limit','runtime_error','output_limit']);self.assertEqual(read_verdict_counts(note),{'pass':1,'wrong_output':1,'runtime_error':1,'time_limit':1,'output_limit':1,'compile_error':0});self.assertIsNone(read_verdict_counts('Passed 1/2 test cases.'))
    def test_compile_note_roundtrip(self):
        self.assertEqual(read_verdict_counts(attach_verdict_counts('Compilation failed.',['compile_error']*3))['compile_error'],3)
    def test_review_preserves_counts(self):
        old=attach_verdict_counts('Automatic note.',['pass','wrong_output'])
        new=merge_review_note(old,'Instructor override.')
        self.assertTrue(new.startswith('Instructor override.'));self.assertEqual(read_verdict_counts(new),read_verdict_counts(old))
        with self.assertRaises(ValueError):merge_review_note(old,'x'*1000)
        with self.assertRaises(ValueError):merge_review_note(None,old)
    def test_bad_verdict_note(self):
        self.assertIsNone(read_verdict_counts('[verdict-v1: pass=20, wrong_output=20, runtime_error=0, time_limit=0, output_limit=0, compile_error=0]'))
    def test_structured_dispatch_and_activation(self):
        conf=types.ModuleType('django.conf');conf.settings=types.SimpleNamespace(QUIZ_JUDGE_ENABLED=True,QUIZ_JUDGE_STRUCTURED_ASSESSMENTS=False,QUIZ_JUDGE_IMAGE='trusted:3')
        with patch.dict(sys.modules,{'django.conf':conf}),patch.object(j.shutil,'which',return_value='docker'),patch.object(j,'_run_sandbox',return_value={'status':'success','stdout':'4','stderr':'','exit_code':0}) as run:
            raw=json.dumps(function_config()); answer=json.dumps({'language':'python','code':'def twice(n):return n*2'})
            with self.assertRaises(j.JudgeUnavailable):j.evaluate_code(raw,answer,10)
            with self.assertRaises(j.JudgeUnavailable):j.evaluate_code(raw,"null",10)
            run.assert_not_called();conf.settings.QUIZ_JUDGE_STRUCTURED_ASSESSMENTS=True
            score,correct,note=j.evaluate_code(raw,answer,10)
            self.assertEqual((score,correct),(10,True));self.assertEqual(read_verdict_counts(note)['pass'],1)
            payload=run.call_args.args[2];self.assertEqual(payload['mode'],'custom');self.assertNotIn('tests',payload);self.assertEqual(payload['input'],'[2]')


class Capacity(unittest.TestCase):
    def test_disabled(self):
        with patch.object(cap,'_configured',return_value=('',None)):
            self.assertIsNone(cap.shared_rate('judge_exec',1,2,60))
            with cap.sandbox_slot(90): pass
    def test_shared_rate(self):
        client=Mock();client.eval.return_value=0
        with patch.object(cap,'_configured',return_value=('redis://test',None)),patch.object(cap,'_client',return_value=client):
            self.assertFalse(cap.shared_rate('judge_exec',7,2,60));self.assertEqual(client.eval.call_args.args[2],'edusphere:judge:rate:judge_exec:7')
    def test_lease_success_release(self):
        client=Mock();client.eval.return_value=1
        with patch.object(cap,'_configured',return_value=('redis://test',types.SimpleNamespace(QUIZ_JUDGE_GLOBAL_CONCURRENCY=3))),patch.object(cap,'_client',return_value=client):
            with cap.sandbox_slot(90): pass
            self.assertEqual(client.zrem.call_args.args[1],client.eval.call_args.args[-1])
    def test_lease_capacity_rejected(self):
        client=Mock();client.eval.return_value=0
        with patch.object(cap,'_configured',return_value=('redis://test',None)),patch.object(cap,'_client',return_value=client),self.assertRaises(cap.CapacityUnavailable):
            with cap.sandbox_slot(90):self.fail('Must not dispatch')
    def test_lease_failed_dispatch_retained(self):
        client=Mock();client.eval.return_value=1
        with patch.object(cap,'_configured',return_value=('redis://test',None)),patch.object(cap,'_client',return_value=client),self.assertRaises(RuntimeError):
            with cap.sandbox_slot(90): raise RuntimeError('fixture')
        client.zrem.assert_not_called()
    def test_configured_store_failure_fail_closed(self):
        with patch.object(cap,'_configured',return_value=('redis://test',None)),patch.object(cap,'_client',side_effect=OSError),self.assertRaises(cap.CapacityUnavailable):cap.shared_rate('judge_exec',1,2,60)
