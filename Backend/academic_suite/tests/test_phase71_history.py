import unittest
from types import SimpleNamespace as U
from test_phase69_persistence import Repo,A,S,I
from academic_suite.phase71_history import extension_history,policy_history
from academic_suite.phase68_extensions import grant
from academic_suite.phase69_policy import admin_policy
from core.exceptions import BusinessRuleError,PermissionDeniedError,ValidationError
class HistoryRepo(Repo):
    def extension_history(self,a,s):return [dict(r,approved_by=1.,approved_at='now') for r in self.rows]
    def policy_history(self,p,before=None):return [dict(r,approved_by=1.,approved_at='now') for r in reversed(self.policies) if before is None or r['revision']<before][:31]
class HistoryTests(unittest.TestCase):
    def setUp(self):self.r=HistoryRepo()
    def save(self,n=0):return admin_policy(A,8,self.r,dict(expected_revision=n,confirm=True,repeat_policy='REVIEW',pass_point=4,target_credits=120,required_course_ids=[10],reason='Approved policy revision'))
    def grant(self,n=0,day=15):return grant(A,3,5,dict(expected_revision=n,confirm=True,new_due_local=f'2026-12-{day}T12:00:00.000000',reason='Approved deadline extension'),self.r)
    def test_grant_history(self):
        self.grant();self.grant(1,20);r=extension_history(A,3,5,self.r);self.assertEqual([x['revision'] for x in r['items']],[1,2]);self.assertEqual(r['current_revision'],2)
    def test_missing_revision(self):
        self.grant();self.r.rows[0]['revision']=2
        with self.assertRaises(BusinessRuleError):extension_history(A,3,5,self.r)
    def test_policy_history(self):
        for n in range(32):self.save(n)
        r=policy_history(A,8,self.r);self.assertEqual(len(r['items']),30);self.assertEqual(r['next_before_revision'],3);self.assertEqual([x['revision'] for x in policy_history(A,8,self.r,3)['items']],[2,1]);self.assertNotIn('items',r['items'][0])
    def test_roles(self):
        for u in (S,I):
            with self.assertRaises(PermissionDeniedError):policy_history(u,8,self.r)
            with self.assertRaises(PermissionDeniedError):extension_history(u,3,5,self.r)
    def test_invalid_cursor(self):
        with self.assertRaises(ValidationError):policy_history(A,8,self.r,True)
    def test_empty(self):
        self.assertEqual(extension_history(A,3,5,self.r)['items'],[]);self.assertEqual(policy_history(A,8,self.r)['items'],[])
