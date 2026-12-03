import copy,unittest
from plan_rc2a_activation import validate
from test_rc2a_native import fixtures,POLICY,BENCH
from test_rc1_native_gate import IMAGE_IDS

class ActivationPlan(unittest.TestCase):
    def receipt(self):return {'status':'PASS','features_activated':False,'source_manifest_sha256':'a'*64,'source_files':1,'image_id':IMAGE_IDS[0],'results':[{'scenario':x[0],'pass_':True} for x in list(fixtures())+POLICY],'benchmarks':[{'language':x[0],'pass_':True,'samples':{'batch':[.5,.6],'isolated':[1,1.2]}} for x in BENCH],'repeats':2}
    def check(self,r,limit=2):return validate(r,'a'*64,1,limit)
    def test_plan_never_activates_other_modes(self):
        plan=self.check(self.receipt());self.assertEqual(plan['QUIZ_JUDGE_ISOLATED_CASES'],'true');self.assertEqual(plan['QUIZ_JUDGE_ISOLATED_DATA_SCIENCE_CASES'],'false');self.assertEqual(plan['QUIZ_JUDGE_STRUCTURED_ASSESSMENTS'],'false');self.assertEqual(plan['QUIZ_JUDGE_PRIVATE_VERDICT_HISTORY'],'false')
    def test_wrong_source_rejected(self):
        r=self.receipt();r['source_manifest_sha256']='b'*64;self.assertRaises(ValueError,self.check,r)
    def test_missing_scenario_rejected(self):
        r=self.receipt();r['results'].pop();self.assertRaises(ValueError,self.check,r)
    def test_failed_scenario_rejected(self):
        r=self.receipt();r['results'][0]['pass_']=False;self.assertRaises(ValueError,self.check,r)
    def test_slow_benchmark_rejected(self):self.assertRaises(ValueError,self.check,self.receipt(),1)
    def test_bad_timing_rejected(self):
        r=self.receipt();r['benchmarks'][0]['samples']['isolated'][0]=float('nan');self.assertRaises(ValueError,self.check,r)
if __name__=='__main__':unittest.main()
