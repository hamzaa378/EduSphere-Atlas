import importlib.util,json,unittest
from pathlib import Path
spec=importlib.util.spec_from_file_location('cross_account',Path(__file__).resolve().parents[2]/'scripts/test_rc3g1_cross_account_native.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
F={k:i+1 for i,k in enumerate(sorted(m.KEYS))}
class PlanTests(unittest.TestCase):
    def test_missing_and_invalid(self):
        for f in ({},dict(F,student_a=True),dict(F,teacher_a=F['student_a']),dict(F,assignment_a=F['assignment_b'])):
            with self.assertRaises(ValueError):m.validate_fixture(f)
    def test_identity_mismatch_stops_requests(self):
        calls=[]
        def read(role,path,identity):calls.append(path);return 200,b'{}'
        r=m.audit(F,read);self.assertEqual(r['status'],'REVIEW');self.assertEqual(calls,['auth/me/']*5)
    def test_positive_and_negative_controls(self):
        expected={(role,path):codes[0] for _,role,path,codes in m.cases(F)}
        def read(role,path,identity):
            if identity:return 200,json.dumps({'role':m.ROLES[role],'user_id':F[role],'account_status':'ACTIVE'})
            return expected[role,path],b''
        r=m.audit(F,read);self.assertEqual(r['status'],'PASS_SELECTED_NATIVE_READS');self.assertEqual(len(r['checks']),r['expected_checks']);self.assertNotIn('user_id',str(r));self.assertFalse(r['writes_performed'])
    def test_wrong_positive_control_fails(self):
        def read(role,path,identity):
            if identity:return 200,json.dumps({'role':m.ROLES[role],'user_id':F[role],'account_status':'ACTIVE'})
            return 404,b''
        self.assertEqual(m.audit(F,read)['status'],'REVIEW')
