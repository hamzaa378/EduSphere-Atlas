"""Portable protocol and authoring tests. No Docker, native Oracle or student execution."""
import json
import sys
import types
import unittest
from decimal import Decimal
from unittest.mock import patch
from quiz import coding_judge as judge
from quiz.project_bundle import pack
import test_phase5_quiz_reference as reference_tests

CONFIG = {'languages':['python'], 'tests':[
    {'input':'PUBLIC INPUT','expected_output':'PUBLIC ANSWER','weight':2,'hidden':False},
    {'input':'PRIVATE INPUT','expected_output':'PRIVATE ANSWER','weight':8,'hidden':True},
]}
ANSWER = json.dumps({'language':'python','code':'print(1)'})
GOOD = dict(status='graded',comparison_protocol=3,outcomes=['pass','wrong_output'],passed_weight=2,total_weight=10,passed=1,total=2)

class Diagnostics(unittest.TestCase):
    def setUp(self):
        conf=types.ModuleType('django.conf');conf.settings=types.SimpleNamespace(QUIZ_JUDGE_ENABLED=True,QUIZ_JUDGE_IMAGE='trusted:3')
        self.addCleanup(patch.stopall)
        patch.dict(sys.modules,{'django':types.ModuleType('django'),'django.conf':conf}).start()
        patch.object(judge.shutil,'which',return_value='docker').start()
        self.runner=patch.object(judge.subprocess,'run').start()
    def grade(self, report, sink=None):
        self.runner.return_value=types.SimpleNamespace(returncode=0,stdout=json.dumps(report))
        return judge.evaluate_code(json.dumps(CONFIG),ANSWER,Decimal('100'),instructor_diagnostics=sink)
    def test_weighted_diagnostics(self):
        rows=[];score,passed,note=self.grade(GOOD,rows)
        self.assertEqual((score,passed),(Decimal('20.00'),False))
        self.assertEqual(rows,[dict(case_number=1,hidden=False,weight=2,outcome='pass',earned_weight=2),dict(case_number=2,hidden=True,weight=8,outcome='wrong_output',earned_weight=0)])
        self.assertNotIn('PRIVATE',json.dumps(rows));self.assertNotIn('PRIVATE',note)
    def test_standard_contract_unchanged(self):
        result=self.grade(GOOD);self.assertEqual(len(result),3);self.assertNotIn('PRIVATE',str(result));self.assertNotIn('case_number',str(result))
    def test_invalid_protocol_produces_no_details(self):
        rows=[{'stale':True}]
        with self.assertRaises(judge.JudgeUnavailable):self.grade(dict(GOOD,outcomes=['wrong_output','pass']),rows)
        self.assertEqual(rows,[])
    def test_legacy_aggregate_only(self):
        legacy=dict(GOOD,comparison_protocol=2);legacy.pop('outcomes');rows=[]
        self.assertEqual(self.grade(legacy,rows)[0],20);self.assertEqual(rows,[])
    def test_compile_error_details(self):
        rows=[];result=self.grade(dict(GOOD,status='compile_error',outcomes=['compile_error']*2,passed_weight=0,passed=0),rows)
        self.assertEqual(result[0],0);self.assertTrue(all(r['outcome']=='compile_error' and r['earned_weight']==0 for r in rows))
    def test_no_source_or_raw_output_projection(self):
        rows=[];self.grade(dict(GOOD,stdout='PRIVATE ANSWER',debug='PRIVATE INPUT'),rows)
        self.assertEqual(set(rows[0]),{'case_number','hidden','weight','outcome','earned_weight'})
    def test_multifile_reference_uses_same_validated_bundle(self):
        source=pack('python','from helper import answer\nprint(answer)',{'helper.py':'answer=1'})
        self.assertEqual(judge.validate_submission({'language':'python','code':source},['python'])['code'],source)
    def test_invalid_unicode_is_configuration_error(self):
        bad={'languages':['python'],'tests':[{'input':'\ud800','expected_output':'x'}]}
        with self.assertRaises(judge.CodingConfigurationError):judge.validate_config(bad)

class ReferenceProjection(unittest.TestCase):
    def test_authorized_service_projects_only_diagnostics_and_no_writes(self):
        d=reference_tests.QuizReferenceChecks().deps()
        def grade(*args, instructor_diagnostics):
            instructor_diagnostics.append(dict(case_number=1,hidden=True,weight=1,outcome='pass',earned_weight=1))
            return Decimal('100'),True,'Passed 1/1 test cases.'
        d['evaluate_code'].side_effect=grade
        result=reference_tests.isolated_method(d)('INSTRUCTOR',12,5,8,'python','print(1)')
        self.assertTrue(result['diagnostics_available']);self.assertEqual(result['case_results'][0]['earned_weight'],1)
        self.assertFalse(result['saved']);self.assertFalse(result['official_marks_updated'])
    def test_unauthorized_service_never_runs_grader(self):
        d=reference_tests.QuizReferenceChecks().deps();d['question_access_for_instructor'].return_value=False
        with self.assertRaises(d['PermissionDeniedError']):reference_tests.isolated_method(d)('INSTRUCTOR',12,5,8,'python','print(1)')
        d['evaluate_code'].assert_not_called()
