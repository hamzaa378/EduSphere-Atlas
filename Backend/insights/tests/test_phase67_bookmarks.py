import unittest
from contextlib import contextmanager
from types import SimpleNamespace as U
from insights.phase67_bookmarks import change
from core.exceptions import BusinessRuleError,NotFoundError,PermissionDeniedError,ValidationError
S=U(role='STUDENT',user_id=5,is_authenticated=True)
class Repo:
    def __init__(self):self.saved={(8,1)};self.lock=None;self.cap=False
    @contextmanager
    def transaction(self):yield
    def lock_user(self,u):self.lock=u
    def allowed(self,u,m):return m==1
    def exists(self,u,m):return (u,m) in self.saved
    def count(self,u):return 500 if self.cap else len([x for x in self.saved if x[0]==u])
    def add(self,u,m):assert self.lock==u;self.saved.add((u,m))
    def remove(self,u,m):assert self.lock==u;self.saved.discard((u,m))
class Bookmarks(unittest.TestCase):
    def setUp(self):self.r=Repo()
    def test_idempotent(self):
        for _ in range(2):change(S,1,{'saved':True},self.r)
        self.assertEqual(self.r.saved,{(5,1),(8,1)})
    def test_private_remove(self):
        change(S,1,{'saved':False},self.r);self.assertEqual(self.r.saved,{(8,1)})
    def test_denied(self):
        with self.assertRaises(NotFoundError):change(S,2,{'saved':True},self.r)
    def test_invalid(self):
        for p in ({'saved':1},{'saved':False,'user_id':8},{}):
            with self.assertRaises(ValidationError):change(S,1,p,self.r)
    def test_unauthenticated(self):
        with self.assertRaises(PermissionDeniedError):change(U(role='STUDENT',is_authenticated=False),1,{'saved':True},self.r)
    def test_cap(self):
        self.r.cap=True
        with self.assertRaises(BusinessRuleError):change(S,1,{'saved':True},self.r)
