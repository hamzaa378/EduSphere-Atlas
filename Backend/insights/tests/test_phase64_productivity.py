import ast
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock

ROOT=Path(__file__).resolve().parents[3]
class Denied(Exception):pass
class Invalid(Exception):pass

def sandbox(path,**extra):
    tree=ast.parse((ROOT/path).read_text())
    env=dict(PermissionDeniedError=Denied,ValidationError=Invalid,fetch_all=Mock(return_value=[]),fetch_one=Mock(return_value={'n':7}),t=lambda n:'OWNER.'+n,table=lambda n:'OWNER.'+n,_iso=lambda d:d,**extra)
    nodes=[x for x in tree.body if isinstance(x,ast.FunctionDef) or isinstance(x,ast.Assign) and all(isinstance(k,ast.Name) and k.id in ('PAGE','MATERIAL_TYPES') for k in x.targets)]
    exec(compile(ast.Module(body=nodes,type_ignores=[]),str(path),'exec'),env)
    return env

def user(role='STUDENT',sid=8,iid=9):return SimpleNamespace(role=role,student_id=sid,instructor_id=iid,user_id=17)
def material(n):return dict(material_id=n,offering_id=4,material_title='Notes',material_type='PDF',material_url=None,uploaded_at=None,course_code='CS1',course_name='Systems',uploaded_by_user_id=99)
def activity(n):return dict(kind='ASSIGNMENT',activity_id=n,title='Work',deadline='2026-01-01',course_code='CS1',offering_id=4,is_practice='N',progress='NO_SUBMISSION_RECORDED',marks=10)

class Productivity(TestCase):
    def setUp(self):self.e=sandbox('Backend/insights/phase64_productivity.py');self.q=self.e['fetch_all'];self.library=self.e['resource_library'];self.tasks=self.e['historical_tasks']
    def test_student_resource_scope(self):
        self.library(user(),' SQL_% ','PDF','42');sql,p=self.q.call_args.args
        self.assertIn("e.ENROLLMENT_STATUS IN ('ENROLLED','COMPLETED')",sql);self.assertIn('e.STUDENT_ID=?',sql);self.assertEqual(p,(8,'PDF','sql_%','sql_%','sql_%',42));self.assertNotIn('sql_%',sql)
    def test_instructor_resource_scope(self):
        self.library(user('INSTRUCTOR'));sql,p=self.q.call_args.args;self.assertIn('i.INSTRUCTOR_ID=?',sql);self.assertEqual(p,(9,))
    def test_admin_resource_scope(self):
        self.library(user('ADMIN'));self.assertEqual(self.q.call_args.args[1],())
    def test_denied(self):
        for u in (user('OTHER'),user(sid=None),user('INSTRUCTOR',iid=None)):
            with self.assertRaises(Denied):self.library(u)
        self.q.assert_not_called()
    def test_resource_validation(self):
        for params in [('x'*161,'ALL',None),('','UNKNOWN',None),('','ALL','0'),('','ALL','2 OR 1=1'),('bad\n','ALL',None)]:
            with self.assertRaises(Invalid):self.library(user(),*params)
        self.q.assert_not_called()
    def test_resource_cursor_projection(self):
        self.q.return_value=[material(n) for n in range(90,59,-1)];out=self.library(user());self.assertEqual(len(out['items']),30);self.assertEqual(out['next_cursor'],61);self.assertNotIn('uploaded_by_user_id',out['items'][0])
    def test_bookmark_scope_and_bind_order(self):
        u=user();u.user_id=17
        self.q.return_value=[dict(material(3),saved=1)]
        r=self.library(u,'sql','PDF',42,bookmarks_enabled=True,saved_only=True);sql,params=self.q.call_args.args
        self.assertEqual(params,(17,8,'PDF','sql','sql','sql',42,17));self.assertEqual(sql.count('b.USER_ID=?'),2);self.assertIn('e.STUDENT_ID=?',sql);self.assertTrue(r['items'][0]['saved'])
    def test_resource_empty(self):self.assertEqual(self.library(user()),{'items':[],'has_more':False,'next_cursor':None})
    def test_historical_roles(self):
        for u in (user('ADMIN'),user('INSTRUCTOR'),user(sid=None)):
            with self.assertRaises(Denied):self.tasks(u)
        self.q.assert_not_called()
    def test_historical_scope(self):
        self.tasks(user(),365,'ALL','NO_SUBMISSION_RECORDED',30);sql,p=self.q.call_args.args
        self.assertEqual(p,(8,8,365,8,8,8,365,8,'NO_SUBMISSION_RECORDED',30));self.assertIn('UNION ALL',sql);self.assertEqual(sql.count('e.STUDENT_ID=?'),2);self.assertEqual(sql.count('TRUNC(e.ENROLLMENT_DATE)'),2);self.assertIn('WHERE PROGRESS=?',sql);self.assertNotIn('FINAL_MARKS',sql)
    def test_assignment_only(self):self.tasks(user(),90,'ASSIGNMENT');self.assertNotIn('QUIZ_ATTEMPT',self.q.call_args.args[0])
    def test_quiz_only(self):self.tasks(user(),90,'QUIZ');self.assertNotIn('ASSIGNMENT_SUBMISSION',self.q.call_args.args[0])
    def test_history_invalid(self):
        for params in [(366,'ALL','ALL',0),(0,'ALL','ALL',0),(True,'ALL','ALL',0),(90,'EXAM','ALL',0),(90,'ALL','BAD',0),(90,'ALL','ALL',1),(90,'ALL','ALL',6001)]:
            with self.assertRaises(Invalid):self.tasks(user(),*params)
        self.q.assert_not_called()
    def test_history_page(self):
        self.q.return_value=[activity(n) for n in range(31)];out=self.tasks(user());self.assertTrue(out['has_more']);self.assertEqual(len(out['items']),30);self.assertNotIn('marks',out['items'][0])
    def test_history_limit(self):
        self.q.return_value=[activity(n) for n in range(31)];out=self.tasks(user(),offset=6000);self.assertFalse(out['has_more']);self.assertTrue(out['limit_reached'])
    def test_route_guards(self):
        s=(ROOT/'Backend/insights/views.py').read_text();self.assertIn('class ResourceLibraryView(InsightView)',s);self.assertIn('class HistoricalTasksView(InsightView)',s);self.assertIn('permission_classes = [IsAcademicPrincipal]',s)

class NotificationSearch(TestCase):
    def setUp(self):self.e=sandbox('Backend/learning/services.py');self.call=self.e['notifications'];self.q=self.e['fetch_all']
    def test_full_search_bound(self):
        result=self.call(user(),search=' A%_ ',kind='APPEAL',unread_only=True,before_id=51);sql,p=self.q.call_args.args
        self.assertEqual(p,(17,'a%_','a%_','a%_','APPEAL',51));self.assertIn('USER_ID=?',sql);self.assertIn('NOTICE_TYPE=?',sql);self.assertIn('INSTR(LOWER(BODY),?)',sql);self.assertEqual(result['unread'],7);self.assertEqual(self.e['fetch_one'].call_args.args[1],(17,))
    def test_search_validation(self):
        for params in [{'search':'x'*161},{'search':False},{'search':'a\x00'},{'kind':'A OR B'},{'kind':None}]:
            with self.assertRaises(Invalid):self.call(user(),**params)
        self.q.assert_not_called()
    def test_no_user(self):
        with self.assertRaises(Denied):self.call(SimpleNamespace(user_id=None),search='test')
        self.q.assert_not_called()

class StudentDirectory(TestCase):
    def setUp(self):self.e=sandbox('Backend/insights/phase64_productivity.py');self.call=self.e['student_directory'];self.q=self.e['fetch_all']
    def test_admin_scope(self):
        for role in ('STUDENT','INSTRUCTOR','OTHER'):
            with self.assertRaises(Denied):self.call(user(role))
        self.q.assert_not_called()
    def test_bound_search_cursor(self):
        self.call(user('ADMIN'),' Ab%_ ',after='22');sql,params=self.q.call_args.args
        self.assertEqual(params,('ab%_','ab%_',22));self.assertIn('STUDENT_ID>?',sql);self.assertIn('FETCH FIRST 31 ROWS ONLY',sql)
    def test_page_minimal(self):
        self.q.return_value=[{'student_id':n,'student_name':'Name','admission_no':'A','email':'private'} for n in range(1,32)];result=self.call(user('ADMIN'));self.assertEqual(result['next_cursor'],30);self.assertNotIn('email',result['items'][0])
    def test_invalid_filters(self):
        for q,c in [('x'*161,None),('',False),('','1 OR 1=1')]:
            with self.assertRaises(Invalid):self.call(user('ADMIN'),q,c)
        self.q.assert_not_called()
