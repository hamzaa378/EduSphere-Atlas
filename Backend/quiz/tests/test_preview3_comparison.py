"""Offline validation of comparator and worker protocol; student code never executed here."""
import json,sys,types,unittest
from unittest.mock import patch
from decimal import Decimal
from quiz import coding_judge as j
from quiz.judge.comparison import advanced_matches,validate_comparison

def case(**kw):return {'input':'','expected_output':'1 2 2','weight':3,**kw}
def config(*cases):return {'languages':['python'],'tests':list(cases)}
class Compare(unittest.TestCase):
 def test_unordered(self):
  c=case(comparison='unordered_tokens');self.assertTrue(advanced_matches('2 1 2',c['expected_output'],c));self.assertFalse(advanced_matches('1 1 2',c['expected_output'],c));self.assertFalse(advanced_matches('1 2 2 2',c['expected_output'],c))
 def test_numeric(self):
  c=case(comparison='numeric',expected_output='3.141593 -2 0');self.assertTrue(advanced_matches('3.141592 -2.0000002 0.0000001',c['expected_output'],c));self.assertFalse(advanced_matches('3.14 -2 0',c['expected_output'],c));self.assertFalse(advanced_matches('3.141593 -2',c['expected_output'],c))
 def test_nonfinite(self):
  c=case(comparison='numeric');
  for bad in ('NaN 2 2','inf 2 2','0x1 2 2','1e999 2 2','1e-999 2 2','1_0 2 2','1.0 2 a'):
   with self.subTest(bad=bad):self.assertFalse(advanced_matches(bad,c['expected_output'],c))
 def test_relative_absolute(self):
  c=case(comparison='numeric',absolute_tolerance=0,relative_tolerance=.01)
  self.assertTrue(advanced_matches('100.5','100',c));self.assertFalse(advanced_matches('0.0000001','0',c));self.assertFalse(advanced_matches('102','100',c))
 def test_zero_tolerance(self):
  c=case(comparison='numeric',absolute_tolerance=0,relative_tolerance=0);self.assertTrue(advanced_matches('1e0','1.0',c));self.assertFalse(advanced_matches('1.0000001','1',c))
 def test_config(self):
  c=j.validate_config(config(case(comparison='numeric',accepted_outputs=['1 2 3'])))['tests'][0];self.assertEqual(c['relative_tolerance'],1e-6);self.assertEqual(c['absolute_tolerance'],1e-6)
 def test_invalid_config(self):
  for change in ({'comparison':'unknown'},{'comparison':'numeric','expected_output':'x'},{'comparison':'numeric','accepted_outputs':['NaN']},{'comparison':'numeric','absolute_tolerance':True},{'comparison':'numeric','absolute_tolerance':float('nan')},{'comparison':'numeric','absolute_tolerance':.2},{'comparison':'numeric','absolute_tolerance':-1},{'comparison':'numeric','relative_tolerance':1e-15},{'absolute_tolerance':0}):
   with self.subTest(change=change),self.assertRaises(j.CodingConfigurationError):j.validate_config(config(case(**change)))
 def test_worker_wiring(self):
  # The Docker worker is Linux-only. This host-side test checks only its
  # grading orchestration, never the execution boundary or POSIX limits.
  import importlib.util
  from pathlib import Path
  from tempfile import TemporaryDirectory
  resource_stub=types.ModuleType('resource')
  def forbidden_limit(*args, **kwargs):
   raise AssertionError('Offline test must not execute the resource limiter')
  resource_stub.setrlimit=forbidden_limit
  spec=importlib.util.spec_from_file_location('preview3_worker',Path(j.__file__).parent/'judge/worker.py')
  worker=importlib.util.module_from_spec(spec)
  # Scope the fake module and the worker's sys.path insertion to this test.
  with patch.dict(sys.modules,{'resource':resource_stub}),patch.object(sys,'path',list(sys.path)):
   spec.loader.exec_module(worker)
   cases=[case(comparison='unordered_tokens'),case(comparison='numeric',weight=4),case(weight=3)]
   with TemporaryDirectory() as host_tmp:
    # The container hard-codes /tmp, which need not exist on Windows.
    # Redirect only the mocked worker's temporary-directory factory.
    with patch.object(worker,'tempfile',types.SimpleNamespace(TemporaryDirectory=lambda *,dir: TemporaryDirectory(dir=host_tmp))),patch.object(worker,'_exec',side_effect=[(0,b'2 1 2',''),(0,b'9 9 9',''),(-1,b'','time_limit')]) as execute:
     report=worker.grade({'language':'python','code':'print(1)','tests':cases})
     self.assertEqual(execute.call_count,3)
  self.assertEqual(report,dict(status='graded',comparison_protocol=3,outcomes=['pass','wrong_output','time_limit'],passed_weight=3,total_weight=10,passed=1,total=3))

class Protocol(unittest.TestCase):
 def setUp(self):
  conf=types.ModuleType('django.conf');conf.settings=types.SimpleNamespace(QUIZ_JUDGE_ENABLED=True,QUIZ_JUDGE_IMAGE='trusted:3');self.addCleanup(patch.stopall);patch.dict(sys.modules,{'django':types.ModuleType('django'),'django.conf':conf}).start();patch.object(j.shutil,'which',return_value='docker').start();self.runner=patch.object(j.subprocess,'run').start()
 def grade(self,report,mode='numeric'):
  self.runner.return_value=types.SimpleNamespace(returncode=0,stdout=json.dumps(report));return j.evaluate_code(json.dumps(config(case(comparison=mode),case(weight=7))),json.dumps({'language':'python','code':'print(1)'}),10)
 def good(self):return dict(status='graded',comparison_protocol=3,outcomes=['pass','wrong_output'],passed_weight=3,total_weight=10,passed=1,total=2)
 def test_partial(self):
  marks,correct,note=self.grade(self.good());self.assertEqual(marks,Decimal('3.00'));self.assertFalse(correct);self.assertIn('1 output mismatch',note);self.assertNotIn('1 2 2',note)
 def test_bad_protocol(self):
  for v in (None,2,3.0,True,'3',4):
   with self.subTest(v=v),self.assertRaises(j.JudgeUnavailable):self.grade(dict(self.good(),comparison_protocol=v))
 def test_malformed_details(self):
  for v in (None,[],['pass','pass'],['wrong_output','pass'],['pass','secret'],['pass','compile_error']):
   with self.subTest(v=v),self.assertRaises(j.JudgeUnavailable):self.grade(dict(self.good(),outcomes=v))
 def test_compile(self):
  marks,correct,note=self.grade(dict(self.good(),status='compile_error',outcomes=['compile_error']*2,passed_weight=0,passed=0));self.assertEqual(marks,0);self.assertFalse(correct);self.assertTrue(note.startswith('Compilation failed'))
 def test_legacy_compatible(self):
  report=dict(self.good(),comparison_protocol=2);report.pop('outcomes');self.assertEqual(self.grade(report,'tokens')[0],3)
