import copy,unittest
from contextlib import contextmanager
from types import SimpleNamespace
from administration.phase65_transfer import transfer
from core.exceptions import BusinessRuleError,ValidationError,PermissionDeniedError

ADMIN=SimpleNamespace(role='ADMIN',is_authenticated=True,user_id=7)
BASE=dict(student_id=1,source_offering_id=10,destination_offering_id=11,reason='Correct section placement')
def policy(t,s):return {'prevent_duplicate':True}
class Repo:
 def __init__(self):
  self.enabled=True;self.early=True;self.queue=False;self.fail=None;self.events=[];self.state='ENROLLED';self.dest=False;self.capacity=20;self.occupied=1
  self.targets={n:dict(offering_id=n,course_id=3,semester_id=4,offering_status='OPEN',capacity=20,occupied=1,window_status='OPEN',credits=3,slot_day='MONDAY',start_time='09:00',end_time='10:00') for n in (10,11)}
 def target(self,n):return self.targets.get(n)
 def student(self,s):return dict(student_status='ACTIVE',account_status='ACTIVE',role='STUDENT')
 def history(self,s,t):return [{**self.targets[10],'enrollment_status':self.state}]+([{**self.targets[11],'enrollment_status':'ENROLLED'}] if self.dest else [])
 def early_unused(self,*a):return self.early
 def queue_priority(self,*a):return self.queue
 def write_enabled(self):return self.enabled
 @contextmanager
 def transaction(self):
  save=(self.state,self.dest,list(self.events))
  try:yield
  except Exception:self.state,self.dest,self.events=save;raise
 def lock_bundle(self,ids):self.events.append(('lock',ids))
 def drop(self,*a):self.state='DROPPED';self.events.append('drop')
 def enroll(self,*a):
  if self.fail=='enroll':raise BusinessRuleError('Failed')
  self.dest=True;self.events.append('enroll')
 def audit(self,*a):
  if self.fail=='audit':raise BusinessRuleError('Failed')
  self.events.append('audit')
class Transfer(unittest.TestCase):
 def setUp(self):self.r=Repo()
 def preview(self,**kwargs):return transfer(ADMIN,{**BASE,**kwargs},self.r,policy,'secret',now=1000)
 def commit(self,token,**kwargs):return transfer(ADMIN,{**BASE,'preview_token':token,'confirm':True,**kwargs},self.r,policy,'secret',commit=True,now=1001)
 def test_preview(self):self.assertTrue(self.preview()['can_commit']);self.assertEqual(self.r.events,[])
 def test_disabled(self):
  self.r.enabled=False;self.assertIsNone(self.preview()['preview_token'])
  with self.assertRaises(BusinessRuleError):self.commit('anything')
 def test_commit(self):
  self.assertTrue(self.commit(self.preview()['preview_token'])['transferred']);self.assertEqual(self.r.events,[('lock',[10,11]),'drop','enroll','audit']);self.assertEqual(self.r.state,'DROPPED');self.assertTrue(self.r.dest)
 def test_replay(self):
  p=self.preview()['preview_token'];self.commit(p)
  with self.assertRaises(BusinessRuleError):self.commit(p)
 def test_queue(self):self.r.queue=True;self.assertIn('WAITLIST_PRIORITY',self.preview()['blockers'])
 def test_activity(self):self.r.early=False;self.assertIn('SOURCE_NOT_EARLY_UNUSED',self.preview()['blockers'])
 def test_capacity(self):self.r.targets[11]['occupied']=20;self.assertIn('DESTINATION_FULL',self.preview()['blockers'])
 def test_stale(self):
  p=self.preview()['preview_token'];self.r.targets[11]['occupied']=2
  with self.assertRaises(BusinessRuleError):self.commit(p)
  self.assertEqual(self.r.events,[])
 def test_reason_bound(self):
  with self.assertRaises(BusinessRuleError):self.commit(self.preview()['preview_token'],reason='Another reason')
 def test_expiry(self):
  p=self.preview()['preview_token'];payload={**BASE,'preview_token':p,'confirm':True}
  with self.assertRaises(ValidationError):transfer(ADMIN,payload,self.r,policy,'secret',commit=True,now=1601)
 def test_cross_course(self):
  self.r.targets[11]['course_id']=99
  with self.assertRaises(ValidationError):self.preview()
 def test_no_role(self):
  with self.assertRaises(PermissionDeniedError):transfer(SimpleNamespace(role='STUDENT'),BASE,None,policy,'secret')
 def test_hold(self):self.assertIn('REGISTRATION_HOLD',transfer(ADMIN,BASE,self.r,lambda t,s:{'_registration_hold':True},'secret',now=1000)['blockers'])
 def test_rollback(self):
  for stage in ('enroll','audit'):
   self.r.fail=stage
   with self.assertRaises(BusinessRuleError):self.commit(self.preview()['preview_token'])
   self.assertEqual((self.r.state,self.r.dest,self.r.events),('ENROLLED',False,[]))
 def test_unknown_slot(self):self.r.targets[11]['start_time']=None;self.assertIn('DESTINATION_SLOT_UNKNOWN',self.preview()['blockers'])
 def test_existing_history(self):self.r.dest=True;self.assertIn('DESTINATION_HISTORY_EXISTS',self.preview()['blockers'])
