import unittest,copy,json
from pathlib import Path
from types import SimpleNamespace
from contextlib import contextmanager
from unittest.mock import Mock
from academics.registration_extension import canonical,persistent_policy,policy_admin,student_queue,admin_queue,admin_remove
from academics.registration_bundle import bundle
from administration.lifecycle import rollover
from administration.operations_policy import classify_snapshot,PHASE15_TABLES
from core.exceptions import ValidationError,BusinessRuleError,PermissionDeniedError
from test_phase40_registration import TARGET,ACTIVE
ADMIN=SimpleNamespace(role='ADMIN',user_id=1,is_authenticated=True)
STUDENT=SimpleNamespace(role='STUDENT',user_id=7,student_id=8,is_authenticated=True)
OTHER=SimpleNamespace(role='STUDENT',user_id=10,student_id=9,is_authenticated=True)
SECRET='test-secret'
class Repo:
    def __init__(self):
        self.targets={3:dict(TARGET),4:{**TARGET,'offering_id':4,'course_id':11,'start_time':'11:00','end_time':'12:00'}}
        self.rows=[];self.writes=[];self.hist=[];self.rev=0;self.text=None;self.fail=False;self.fail_enroll=None
    @contextmanager
    def transaction(self):
        old=copy.deepcopy(self.__dict__)
        try:yield
        except Exception:self.__dict__.update(old);raise
    def target(self,oid,lock=False):return self.targets.get(oid)
    def student(self,sid):return dict(student_status='ACTIVE',account_status='ACTIVE',role='STUDENT',program_id=1)
    def history(self,sid,target):return self.hist[:]
    def queue(self,oid):return [r for r in self.rows if r['offering_id']==oid]
    def queue_priority(self,oid):return bool(self.queue(oid))
    def join(self,oid,sid):self.rows.append(dict(ticket_id=1+len(self.rows),offering_id=oid,student_id=sid))
    def remove(self,oid,sid):self.rows=[r for r in self.rows if (r['offering_id'],r['student_id'])!=(oid,sid)]
    def enroll(self,sid,oid):
        if self.fail_enroll==oid:raise BusinessRuleError('Simulated enrollment error')
        self.writes.append(('enroll',sid,oid));self.hist.append({**self.targets[oid],'enrollment_status':'ENROLLED'})
    def audit(self,*args):
        if self.fail:raise BusinessRuleError('Audit failed')
        self.writes.append(args)
    def lock_bundle(self,ids):pass
    def policy_row(self,term,lock=False):return dict(policy_json=self.text,revision=self.rev)
    def set_policy(self,term,text,expected):self.text=text;self.rev+=1
    def validate_references(self,raw):pass

def no_policy(t,s):return {}
class PolicyTests(unittest.TestCase):
    def test_program_limit(self):
        raw={'defaults':{'credit_limit':20},'program_credit_limits':{'1':15},'courses':{'10':{'prerequisites':{'12':7}}}}
        text,_,_=canonical(2,raw);p=persistent_policy(2,text,TARGET,1)
        self.assertEqual(p['credit_limit'],'15');self.assertEqual(p['prerequisites'],{'12':'7'})
        self.assertEqual(persistent_policy(2,text,TARGET,2)['credit_limit'],'20')
    def test_invalid_programs(self):
        for key,val in [('01',3),('1',0),('1',True),('0',3),('1',201)]:
            with self.assertRaises(ValidationError):canonical(2,{'program_credit_limits':{key:val}})
    def test_invalid_policy(self):
        for raw in ({'unknown':1},{'courses':{'10':{'corequisites':[10]}}},{'defaults':{'credit_limit':float('nan')}}):
            with self.assertRaises(ValidationError):canonical(2,raw)
    def test_read_update_clear(self):
        r=Repo();self.assertIsNone(policy_admin(ADMIN,2,r)['policy']);p={'policy':{'defaults':{'credit_limit':18}},'expected_revision':0,'confirm':True}
        self.assertEqual(policy_admin(ADMIN,2,r,p)['revision'],1)
        self.assertFalse(policy_admin(ADMIN,2,r,{**p,'expected_revision':1})['changed'])
        self.assertIsNone(policy_admin(ADMIN,2,r,{'policy':None,'expected_revision':1,'confirm':True})['policy'])
    def test_stale(self):
        r=Repo();r.rev=2
        with self.assertRaises(BusinessRuleError):policy_admin(ADMIN,2,r,{'policy':{},'expected_revision':0,'confirm':True})
        self.assertIsNone(r.text)
    def test_audit_rollback(self):
        r=Repo();r.fail=True
        with self.assertRaises(BusinessRuleError):policy_admin(ADMIN,2,r,{'policy':{},'expected_revision':0,'confirm':True})
        self.assertEqual(r.rev,0);self.assertIsNone(r.text)
    def test_denied(self):
        r=Mock()
        with self.assertRaises(PermissionDeniedError):policy_admin(STUDENT,2,r)
        self.assertEqual(r.mock_calls,[])
class QueueTests(unittest.TestCase):
    def setUp(self):self.r=Repo();self.r.targets[3]['occupied']=20
    def join(self,user=STUDENT):return student_queue(user,3,self.r,no_policy,'join')
    def test_isolation_and_position(self):
        self.assertEqual(self.join()['position'],1);self.assertEqual(self.join(OTHER)['position'],2)
        self.assertFalse(self.join()['changed']);self.assertFalse(self.r.hist)
        self.assertNotIn('student_id',student_queue(OTHER,3,self.r,no_policy))
    def test_cancel_own(self):
        self.join();self.join(OTHER);student_queue(STUDENT,3,self.r,no_policy,'cancel')
        self.assertEqual(student_queue(OTHER,3,self.r,no_policy)['position'],1)
    def test_no_join_open_seat(self):
        self.r.targets[3]['occupied']=19
        with self.assertRaises(BusinessRuleError):self.join()
    def test_closed(self):
        self.r.targets[3]['window_status']='CLOSED'
        with self.assertRaises(BusinessRuleError):self.join()
    def test_prerequisite(self):
        with self.assertRaises(BusinessRuleError):student_queue(STUDENT,3,self.r,lambda t,s:{'prerequisites':{'12':7}},'join')
    def test_fifo_and_capacity(self):
        self.join();self.join(OTHER)
        with self.assertRaises(BusinessRuleError):admin_queue(ADMIN,3,self.r,{'ticket_id':1,'confirm':True},no_policy)
        self.r.targets[3]['occupied']=19
        with self.assertRaises(BusinessRuleError):admin_queue(ADMIN,3,self.r,{'ticket_id':2,'confirm':True},no_policy)
        self.assertEqual(admin_queue(ADMIN,3,self.r,{'ticket_id':1,'confirm':True},no_policy)['student_id'],8)
        self.assertEqual(self.r.rows[0]['student_id'],9)
    def test_promotion_revalidates(self):
        self.join();self.r.targets[3]['occupied']=19
        with self.assertRaises(BusinessRuleError):admin_queue(ADMIN,3,self.r,{'ticket_id':1,'confirm':True},lambda t,s:{'credit_limit':1})
        self.assertEqual(len(self.r.rows),1);self.assertFalse(self.r.hist)
    def test_promotion_audit_rollback(self):
        self.join();self.r.targets[3]['occupied']=19;self.r.fail=True
        with self.assertRaises(BusinessRuleError):admin_queue(ADMIN,3,self.r,{'ticket_id':1,'confirm':True},no_policy)
        self.assertEqual(len(self.r.rows),1);self.assertFalse(self.r.hist)
    def test_admin_remove_reason(self):
        self.join();self.join(OTHER)
        with self.assertRaises(ValidationError):admin_remove(ADMIN,3,self.r,{'ticket_id':1,'reason':'no','confirm':True})
        admin_remove(ADMIN,3,self.r,{'ticket_id':1,'reason':'Student requested cancellation','confirm':True});self.assertEqual(len(self.r.rows),1)
    def test_admin_scope(self):
        r=Mock()
        with self.assertRaises(PermissionDeniedError):admin_queue(STUDENT,3,r)
        self.assertEqual(r.mock_calls,[])
class BundleTests(unittest.TestCase):
    def setUp(self):self.r=Repo();self.payload={'offering_ids':[4,3]}
    def policy(self,t,s):return {'corequisites':[11 if t['course_id']==10 else 10],'credit_limit':7}
    def preview(self,policy=None):return bundle(STUDENT,self.payload,self.r,policy or self.policy,SECRET,now=100)
    def test_mutual_coreq(self):
        p=self.preview();self.assertTrue(p['can_commit']);self.assertFalse(self.r.writes)
        out=bundle(STUDENT,{**self.payload,'confirm':True,'preview_token':p['preview_token']},self.r,self.policy,SECRET,commit=True,now=101)
        self.assertEqual(out['offering_ids'],[3,4]);self.assertEqual(len(self.r.hist),2)
    def test_total_credit(self):self.assertFalse(self.preview(lambda t,s:{'credit_limit':6})['can_commit'])
    def test_conflict(self):
        self.r.targets[4]['start_time']='09:30';self.assertFalse(self.preview(lambda t,s:{'prevent_clash':True})['can_commit'])
    def test_queue(self):
        self.r.join(3,9);self.assertFalse(self.preview()['can_commit'])
    def test_different_semester(self):
        self.r.targets[4]['semester_id']=3
        with self.assertRaises(ValidationError):self.preview()
    def test_duplicate_course(self):
        self.r.targets[4]['course_id']=10
        with self.assertRaises(ValidationError):self.preview()
    def test_stale(self):
        p=self.preview();self.r.targets[3]['occupied']=20
        with self.assertRaises(BusinessRuleError):bundle(STUDENT,{**self.payload,'confirm':True,'preview_token':p['preview_token']},self.r,self.policy,SECRET,commit=True,now=101)
    def test_rollback_second(self):
        p=self.preview();self.r.fail_enroll=4
        with self.assertRaises(BusinessRuleError):bundle(STUDENT,{**self.payload,'confirm':True,'preview_token':p['preview_token']},self.r,self.policy,SECRET,commit=True,now=101)
        self.assertFalse(self.r.hist);self.assertFalse(self.r.writes)
    def test_other_user(self):
        p=self.preview()
        with self.assertRaises(BusinessRuleError):bundle(OTHER,{**self.payload,'confirm':True,'preview_token':p['preview_token']},self.r,self.policy,SECRET,commit=True,now=101)
class RolloverRepo(Repo):
    def __init__(self):
        super().__init__();self.terms=[dict(semester_id=2,start_date='2025-01-01',end_date='2025-05-01',today='2025-01-01'),dict(semester_id=3,start_date='2025-09-01',end_date='2025-12-31',today='2025-01-01')]
        self.offerings=[{**TARGET,'section_code':'A','instructor_ids':[4]}, {**self.targets[4],'section_code':'A','instructor_ids':[4]}];self.active=[4]
    def snapshot(self,source,target,lock=False):return self.terms,self.offerings,self.active
    def create(self,actor,row):
        if self.fail and self.writes:raise BusinessRuleError('second create fails')
        self.writes.append(row);self.offerings.append({**row,'offering_id':100+len(self.writes)});return {'offering_id':100+len(self.writes)}
class RolloverTests(unittest.TestCase):
    def setUp(self):self.r=RolloverRepo();self.p=dict(source_semester_id=2,target_semester_id=3,offering_ids=[3,4],copy_instructors=True)
    def preview(self):return rollover(ADMIN,self.p,self.r,SECRET,now=100)
    def commit(self,p):return rollover(ADMIN,{**self.p,'confirm':True,'preview_token':p['preview_token']},self.r,SECRET,commit=True,now=101)
    def test_commit_planned_only(self):
        p=self.preview();self.assertTrue(p['can_commit']);self.assertEqual(self.r.writes,[]);self.assertEqual(self.commit(p)['created_count'],2)
        for row in self.r.writes:self.assertEqual(row['offering_status'],'PLANNED');self.assertNotIn('enrollment',row)
    def test_duplicate_target(self):
        self.r.offerings.append({**self.r.offerings[0],'offering_id':99,'semester_id':3});self.assertFalse(self.preview()['can_commit'])
    def test_conflict(self):
        self.r.offerings[1]['start_time']='09:30';self.assertFalse(self.preview()['can_commit'])
    def test_inactive(self):self.r.active=[];self.assertFalse(self.preview()['can_commit'])
    def test_no_copy_instructors(self):self.r.active=[];self.p['copy_instructors']=False;self.assertTrue(self.preview()['can_commit'])
    def test_bad_order(self):
        self.r.terms[1]['start_date']='2025-02-01'
        with self.assertRaises(BusinessRuleError):self.preview()
    def test_stale(self):
        p=self.preview();self.r.offerings[0]['capacity']=5
        with self.assertRaises(BusinessRuleError):self.commit(p)
    def test_rollback(self):
        p=self.preview();self.r.fail=True
        with self.assertRaises(BusinessRuleError):self.commit(p)
        self.assertFalse(self.r.writes);self.assertEqual(len(self.r.offerings),2)
    def test_denied(self):
        with self.assertRaises(PermissionDeniedError):rollover(STUDENT,self.p,self.r,SECRET)
class Contracts(unittest.TestCase):
    root=Path(__file__).resolve().parents[3]
    def test_routes(self):
        for path,name in [('academics/urls.py','BundleCommitView'),('administration/urls.py','RolloverCommitView'),('academics/urls.py','StudentQueueView')]:self.assertIn(name,(self.root/'Backend'/path).read_text())
    def test_health(self):
        self.assertEqual(classify_snapshot(57,0,PHASE15_TABLES,extension=True,queue_visible=True)['status'],'PASS');self.assertEqual(classify_snapshot(57,0,PHASE15_TABLES,extension=True)['status'],'REVIEW')
    def test_queue_isolated(self):
        s=(self.root/'Backend/academics/registration_extension_repository.py').read_text();self.assertIn('INSERT INTO {t("EDU41_WAITLIST")}',s);self.assertIn("execute_procedure(t('PR_ENROLL_STUDENT')",s)
if __name__=='__main__':unittest.main()
