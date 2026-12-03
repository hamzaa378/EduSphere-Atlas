import json,sys,types,unittest,subprocess
from unittest.mock import patch
from quiz import coding_judge as j
CONFIG=json.dumps({'languages':['python'],'tests':[{'input':'2','expected_output':'4','weight':2,'hidden':True}]})
ANSWER=json.dumps({'language':'python','code':'print(4)'})
GOOD=dict(status='graded',passed_weight=2,total_weight=2,passed=1,total=1)
class Protocol(unittest.TestCase):
 def setUp(self):
  fake=types.ModuleType('django');conf=types.ModuleType('django.conf');conf.settings=types.SimpleNamespace(QUIZ_JUDGE_ENABLED=True,QUIZ_JUDGE_IMAGE='trusted:1');self.settings=conf.settings
  self.addCleanup(patch.stopall);patch.dict(sys.modules,{'django':fake,'django.conf':conf}).start();patch.object(j.shutil,'which',return_value='docker').start();self.runner=patch.object(j,'bounded_run').start();patch.object(j.subprocess,'run',self.runner).start()
 def grade(self,body):
  self.runner.return_value=types.SimpleNamespace(returncode=0,stdout=body);return j.evaluate_code(CONFIG,ANSWER,10)
 def test_good(self):self.assertEqual(str(self.grade(json.dumps(GOOD))[0]),'10.00')
 def test_noninteger(self):
  for v in (True,'2',2.0,2.5):
   with self.subTest(v=v),self.assertRaises(j.JudgeUnavailable):self.grade(json.dumps({**GOOD,'passed_weight':v}))
 def test_oversize(self):
  with self.assertRaises(j.JudgeUnavailable):self.grade(json.dumps({**GOOD,'extra':'X'*9000}))
 def test_invalid_type(self):
  with self.assertRaises(j.JudgeUnavailable):self.grade('[]')
 def test_bad_image(self):
  self.settings.QUIZ_JUDGE_IMAGE='--privileged'
  with self.assertRaises(j.JudgeUnavailable):self.grade(json.dumps(GOOD))
  self.runner.assert_not_called()
 def test_timeout_cleanup(self):
  self.runner.side_effect=[subprocess.TimeoutExpired('docker',90),types.SimpleNamespace(returncode=0)]
  with self.assertRaises(j.JudgeUnavailable):j.evaluate_code(CONFIG,ANSWER,10)
  self.assertEqual(self.runner.call_args_list[1].args[0][:3],['docker','rm','-f'])
 def test_no_host_mounts(self):
  self.grade(json.dumps(GOOD));args=self.runner.call_args.args[0];self.assertNotIn('-v',args);self.assertNotIn('--privileged',args)
  for x in ('--network=none','--read-only','--cap-drop=ALL','--pull=never','--user=10001:10001'):self.assertIn(x,args)
 def test_scratch_invalid(self):
  for body in ('[]','X'*1200001):
   self.runner.return_value=types.SimpleNamespace(returncode=0,stdout=body)
   with self.assertRaises(j.JudgeUnavailable):j.run_custom_code('python','print(1)','')
