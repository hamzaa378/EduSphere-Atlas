import copy,json,unittest
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from academic_suite.phase45_policy import (program_plan,offering_plan,plan,saved_attainment,create_project,project_detail,milestone_change,close_project)
from core.exceptions import ValidationError,BusinessRuleError,NotFoundError,PermissionDeniedError
from administration.operations_policy import classify_snapshot,PHASE15_TABLES

ADMIN=SimpleNamespace(role='ADMIN',is_authenticated=True,user_id=1)
STAFF=SimpleNamespace(role='INSTRUCTOR',is_authenticated=True,instructor_id=7,user_id=2)
OTHER=SimpleNamespace(role='INSTRUCTOR',is_authenticated=True,instructor_id=8,user_id=3)
STUDENT=SimpleNamespace(role='STUDENT',is_authenticated=True,student_id=9,user_id=4)
FOREIGN=SimpleNamespace(role='STUDENT',is_authenticated=True,student_id=10,user_id=5)
PLO={'outcomes':[{'code':'plo1','description':'Analyse engineering problems'}]}
CLO={'threshold_percent':60,'outcomes':[{'code':'clo1','description':'Design algorithms','component_ids':[3,4],'plo_codes':['PLO1']}]}
CREATE={'student_id':9,'semester_id':2,'supervisor_id':7,'kind':'THESIS','title':'Research project','milestones':[{'title':'Proposal','due_date':'2027-01-31'},{'title':'Report','due_date':'2027-05-31'}],'confirm':True}
REVIEW={'expected_revision':1,'confirm':True,'status':'ACCEPTED','feedback':'Accepted proposal'}

def owns(i,o):return i==7 and o==5
class Repo:
    def __init__(self):self.plans={};self.proj={};self.ms={};self.audits=[];self.fail=False;self.pid=1
    @contextmanager
    def transaction(self):
        before=copy.deepcopy((self.plans,self.proj,self.ms,self.audits))
        try:yield
        except Exception:self.plans,self.proj,self.ms,self.audits=before;raise
    def context(self,kind,key,lock=False):return {'program_id':self.pid} if (kind,key) in [('program',1),('offering',5)] else None
    def plan(self,kind,key):return self.plans.get((kind,key))
    def components(self,key):return [3,4]
    def save_plan(self,kind,key,body,current,pr,pid):self.plans[kind,key]={'revision':current+1,'plan_json':body,'program_revision':pr,'program_id':pid}
    def audit(self,*args):
        if self.fail:raise BusinessRuleError('audit failure')
        self.audits.append(args)
    def project_context(self,sid,term,sup):return (date(2027,1,1),date(2027,6,1)) if (sid,term,sup)==(9,2,7) else None
    def project(self,sid,term,lock=False):return self.proj.get((sid,term))
    def milestones(self,sid,term):return self.ms.get((sid,term),[])
    def insert_project(self,sid,term,sup,kind,title,ms):
        self.proj[sid,term]={'student_id':sid,'semester_id':term,'supervisor_id':sup,'project_kind':kind,'title':title,'status':'ACTIVE','revision':1}
        self.ms[sid,term]=[{'milestone_no':i,'title':name,'due_date':str(due),'status':'PENDING'} for i,(name,due) in enumerate(ms,1)]
    def review(self,sid,term,num,status,feedback,expected):
        self.ms[sid,term][num-1].update(status=status,feedback=feedback);self.proj[sid,term]['revision']+=1
    def close(self,sid,term,expected):self.proj[sid,term].update(status='COMPLETED',revision=expected+1)

class Plans(unittest.TestCase):
    def setUp(self):self.r=Repo()
    def program(self,expected=0):return plan(ADMIN,'program',1,self.r,owns,{'expected_revision':expected,'confirm':True,'plan':PLO})
    def course(self,expected=0,pr=1,user=STAFF):return plan(user,'offering',5,self.r,owns,{'expected_revision':expected,'confirm':True,'plan':CLO,'program_revision':pr})
    def test_read_empty(self):self.assertEqual(plan(ADMIN,'program',1,self.r,owns)['revision'],0)
    def test_program_normalizes(self):self.assertEqual(self.program()['plan']['outcomes'][0]['code'],'PLO1')
    def test_program_staff_denied(self):
        with self.assertRaises(PermissionDeniedError):plan(STAFF,'program',1,self.r,owns)
    def test_duplicate(self):
        with self.assertRaises(ValidationError):program_plan({'outcomes':PLO['outcomes']*2})
    def test_byte_limit(self):
        with self.assertRaises(ValidationError):program_plan({'outcomes':[{'code':f'P{i}','description':'𐀀'*240} for i in range(2)]})
    def test_stale(self):
        self.program()
        with self.assertRaises(BusinessRuleError):self.program()
    def test_confirmation(self):
        with self.assertRaises(ValidationError):plan(ADMIN,'program',1,self.r,owns,{'expected_revision':0,'confirm':1,'plan':PLO})
    def test_missing_program(self):
        with self.assertRaises(BusinessRuleError):self.course()
    def test_course_saved(self):self.program();d=self.course();self.assertEqual(d['revision'],1);self.assertFalse(d['stale']);self.assertEqual(d['plan']['outcomes'][0]['plo_codes'],['PLO1'])
    def test_foreign(self):
        self.program()
        with self.assertRaises(PermissionDeniedError):self.course(user=OTHER)
    def test_component_scope(self):
        p=copy.deepcopy(CLO);p['outcomes'][0]['component_ids']=[99]
        with self.assertRaises(ValidationError):offering_plan(p,program_plan(PLO),[3,4])
    def test_plo_scope(self):
        p=copy.deepcopy(CLO);p['outcomes'][0]['plo_codes']=['PLO2']
        with self.assertRaises(ValidationError):offering_plan(p,program_plan(PLO),[3,4])
    def test_program_change_stales_course(self):
        self.program();self.course();self.program(1);self.assertTrue(plan(STAFF,'offering',5,self.r,owns)['stale'])
        with self.assertRaises(BusinessRuleError):self.course(1,1)
        self.assertFalse(self.course(1,2)['stale'])
    def test_program_reassignment_stales_course(self):
        self.program();self.course();self.r.pid=2;self.r.plans['program',2]=self.r.plans['program',1]
        self.assertTrue(plan(STAFF,'offering',5,self.r,owns)['stale'])
    def test_audit_rolls_back(self):
        self.r.fail=True
        with self.assertRaises(BusinessRuleError):self.program()
        self.assertFalse(self.r.plans)
    def test_saved_report(self):
        self.program();self.course();r=saved_attainment(STAFF,5,self.r,owns,lambda o,t:[{'component_id':i,'expected_count':10,'valid_count':8,'achieved_count':6} for i in [3,4]])
        self.assertTrue(r['mapping_saved']);self.assertEqual(r['outcomes'][0]['attainment_percent'],'75.00');self.assertEqual(r['plo_links'],{'CLO1':['PLO1']})
    def test_saved_report_stale(self):
        self.program();self.course();self.program(1)
        with self.assertRaises(BusinessRuleError):saved_attainment(STAFF,5,self.r,owns,lambda *x:[])
    def test_deleted_component_blocks_report(self):
        self.program();self.course()
        with self.assertRaises(ValidationError):saved_attainment(STAFF,5,self.r,owns,lambda o,t:[{'component_id':3,'expected_count':10,'valid_count':8,'achieved_count':6}])

class Research(unittest.TestCase):
    def setUp(self):self.r=Repo()
    def create(self,p=CREATE,user=ADMIN):return create_project(user,p,self.r)
    def review(self,p=REVIEW,user=STAFF,n=1):return milestone_change(user,9,2,n,p,self.r)
    def test_create(self):self.assertEqual(self.create()['revision'],1);self.assertEqual(len(self.r.ms[9,2]),2)
    def test_student_create_denied(self):
        with self.assertRaises(PermissionDeniedError):self.create(user=STUDENT)
    def test_bad_supervisor(self):
        with self.assertRaises(BusinessRuleError):self.create({**CREATE,'supervisor_id':8})
    def test_duplicate(self):
        self.create()
        with self.assertRaises(BusinessRuleError):self.create()
    def test_date_outside(self):
        with self.assertRaises(ValidationError):self.create({**CREATE,'milestones':[{'title':'Late','due_date':'2027-07-01'}]})
    def test_invalid_date(self):
        with self.assertRaises(ValidationError):self.create({**CREATE,'milestones':[{'title':'Bad','due_date':'2027-02-30'}]})
    def test_unsorted_dates(self):
        with self.assertRaises(ValidationError):self.create({**CREATE,'milestones':CREATE['milestones'][::-1]})
    def test_foreign_student(self):
        self.create()
        with self.assertRaises(NotFoundError):project_detail(FOREIGN,9,2,self.r)
    def test_student_reads_own(self):self.create();self.assertEqual(project_detail(STUDENT,9,2,self.r)['project']['title'],CREATE['title'])
    def test_foreign_supervisor(self):
        self.create()
        with self.assertRaises(NotFoundError):self.review(user=OTHER)
    def test_student_cannot_review(self):
        self.create()
        with self.assertRaises(PermissionDeniedError):self.review(user=STUDENT)
    def test_review(self):self.create();self.assertEqual(self.review()['revision'],2);self.assertEqual(self.r.ms[9,2][0]['status'],'ACCEPTED')
    def test_stale_review(self):
        self.create();self.review()
        with self.assertRaises(BusinessRuleError):self.review()
    def test_unknown_milestone(self):
        self.create()
        with self.assertRaises(NotFoundError):self.review(n=3)
    def test_review_rollback(self):
        self.create();self.r.fail=True
        with self.assertRaises(BusinessRuleError):self.review()
        self.assertEqual(self.r.ms[9,2][0]['status'],'PENDING');self.assertEqual(self.r.proj[9,2]['revision'],1)
    def test_create_rollback(self):
        self.r.fail=True
        with self.assertRaises(BusinessRuleError):self.create()
        self.assertFalse(self.r.proj);self.assertFalse(self.r.ms)
    def test_close_requires_all(self):
        self.create()
        with self.assertRaises(BusinessRuleError):close_project(ADMIN,9,2,{'expected_revision':1,'confirm':True},self.r)
    def test_close_and_immutable(self):
        self.create();self.review();self.review({**REVIEW,'expected_revision':2},n=2)
        self.assertEqual(close_project(ADMIN,9,2,{'expected_revision':3,'confirm':True},self.r)['status'],'COMPLETED')
        with self.assertRaises(BusinessRuleError):self.review({**REVIEW,'expected_revision':4})
    def test_close_admin_only(self):
        self.create()
        with self.assertRaises(PermissionDeniedError):close_project(STAFF,9,2,{'expected_revision':1,'confirm':True},self.r)

class Contracts(unittest.TestCase):
    root=Path(__file__).resolve().parents[3]
    def test_routes(self):
        s=(self.root/'Backend/academic_suite/urls.py').read_text();self.assertIn('p45.ResearchReview.as_view()',s);self.assertIn('p45.SavedAttainment.as_view()',s);self.assertIn('p45.IntegrityReview.as_view()',s)
    def test_health(self):
        self.assertEqual(classify_snapshot(61,0,PHASE15_TABLES,extension=True,queue_visible=True,academic=True,academic_visible=True)['status'],'PASS')
        self.assertEqual(classify_snapshot(61,0,PHASE15_TABLES,extension=True,queue_visible=True,academic=True)['status'],'REVIEW')
    def test_sql_contract(self):
        s=(self.root/'Backend/academic_suite/phase45_repository.py').read_text();self.assertIn('FOR UPDATE',s);self.assertIn('AND REVISION=?',s);self.assertIn('AND p.STUDENT_ID=?',s);self.assertIn('AND p.SUPERVISOR_ID=?',s)
    def test_integrity_admin_only(self):self.assertIn('class IntegrityReview(AdminBase)',(self.root/'Backend/academic_suite/phase45_views.py').read_text())

