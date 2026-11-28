import ast
import unittest
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from attendance.phase53_review import build_report, review
from core.exceptions import BusinessRuleError, PermissionDeniedError, NotFoundError, ValidationError

ROOT=Path(__file__).resolve().parents[2]
def row(**kwargs):
    return dict(enrollment_id=1,student_id=2,student_name='Student',admission_no='A',expected=5,recorded=3,present=1,absent=1,late=1,excused=0,**{}) | kwargs

class Repo:
    def __init__(self, allowed=True):self.allowed=allowed;self.calls=[]
    def authorized(self,*args):self.calls.append(('auth',args));return self.allowed
    def rows(self,*args):self.calls.append(('rows',args));return [row()]

def user(role='INSTRUCTOR', **kwargs):return SimpleNamespace(**({'role':role,'is_authenticated':True,'instructor_id':3}|kwargs))

class ReviewTests(unittest.TestCase):
    def test_missing_not_absent(self):
        r=build_report(9,[row()]);s=r['students'][0]
        self.assertEqual((s['missing'],s['absent'],s['observed_rate']),(2,1,66.67))
    def test_zero_recorded(self):
        r=build_report(9,[row(recorded=0,present=0,late=0,absent=0)])['students'][0]
        self.assertIsNone(r['observed_rate']);self.assertEqual(r['missing'],5)
    def test_true_zero_rate(self):
        r=build_report(9,[row(recorded=1,present=0,late=0,absent=1)])['students'][0]
        self.assertEqual(r['observed_rate'],0)
    def test_excused_denominator(self):
        self.assertEqual(build_report(9,[row(recorded=4,excused=1)])['students'][0]['observed_rate'],50)
    def test_empty(self):self.assertEqual(build_report(9,[])['totals']['expected'],0)
    def test_totals(self):
        r=build_report(9,[row(),row(enrollment_id=2,student_id=3)])
        self.assertEqual(r['totals']['missing'],4)
    def test_invalid_counts(self):
        for v in [-1,True,Decimal('NaN'),Decimal('1.5'),'1']:
            with self.subTest(v=v),self.assertRaises(BusinessRuleError):build_report(9,[row(expected=v)])
    def test_mismatch(self):
        for r in [row(recorded=2),row(expected=1),row(student_id=0)]:
            with self.assertRaises(BusinessRuleError):build_report(9,[r])
    def test_duplicate(self):
        for r in [row(student_id=3),row(enrollment_id=3)]:
            with self.assertRaises(BusinessRuleError):build_report(9,[row(),r])
    def test_bound(self):
        with self.assertRaises(BusinessRuleError):build_report(9,[row()]*501)
    def test_private_projection(self):
        self.assertNotIn('remarks',build_report(9,[row(remarks='secret')])['students'][0])
    def test_denied_before_queries(self):
        for u in [user('STUDENT'),user(is_authenticated=False)]:
            repo=Repo()
            with self.assertRaises(PermissionDeniedError):review(u,9,repo)
            self.assertEqual(repo.calls,[])
    def test_foreign(self):
        repo=Repo(False)
        with self.assertRaises(NotFoundError):review(user(),9,repo)
        self.assertEqual(repo.calls,[('auth',(9,3))])
    def test_scoped(self):
        repo=Repo();review(user(),9,repo);self.assertEqual(repo.calls,[('auth',(9,3)),('rows',(9,3))])
    def test_admin(self):
        repo=Repo();review(user('ADMIN'),9,repo);self.assertEqual(repo.calls,[('auth',(9,None)),('rows',(9,None))])
    def test_invalid_id(self):
        with self.assertRaises(ValidationError):review(user(),True,Repo())

class RepositoryTests(unittest.TestCase):
    def test_query_and_bindings(self):
        source=(ROOT/'attendance/phase53_repository.py').read_text()
        tree=ast.parse(source);cls=next(n for n in tree.body if isinstance(n,ast.ClassDef));calls=[]
        def query(sql,params):calls.append((sql,params));return []
        ns={'fetch_all':query,'fetch_one':query,'object_name':lambda n:n,'MAX_ROWS':500}
        exec(compile(ast.Module(body=[cls],type_ignores=[]),'<test>','exec'),ns)
        repo=ns['OracleAttendanceReview']();repo.rows(9,3);sql,params=calls[-1]
        self.assertEqual(params,(9,3));self.assertIn('oi.INSTRUCTOR_ID=?',sql);self.assertIn('cs.SESSION_DATE<TRUNC(SYSDATE)',sql)
        self.assertIn('cs.SESSION_DATE>=TRUNC(e.ENROLLMENT_DATE)',sql);self.assertIn('a.STUDENT_ID=e.STUDENT_ID',sql)
        self.assertIn('FETCH FIRST 501 ROWS ONLY',sql);self.assertIn("IN ('ENROLLED','COMPLETED')",sql)
        repo.rows(9,None);self.assertEqual(calls[-1][1],(9,));self.assertNotIn('oi.INSTRUCTOR_ID',calls[-1][0])
    def test_routes_and_authentication(self):
        self.assertIn('review/<int:offering_id>/',(ROOT/'attendance/urls.py').read_text())
        s=(ROOT/'attendance/phase53_views.py').read_text();self.assertIn('IsInstructorOrAdmin',s);self.assertIn('LMSJWTAuthentication',s)
    def test_legacy_session_scope(self):
        s=(ROOT/'attendance/services.py').read_text();body=s[s.index('def list_sessions'):s.index('def create_session')]
        self.assertIn('student_has_offering(student_id, offering_id)',body);self.assertIn('instructor_owns_offering(instructor_id, offering_id)',body)
        self.assertIn('student_id=request.user.student_id',(ROOT/'attendance/views.py').read_text())
    def test_dashboard_null_not_zero(self):
        s=(ROOT/'academics/repository.py').read_text();self.assertIn('ELSE NULL END AS Attendance_Percentage',s);self.assertIn('a.STUDENT_ID=s.STUDENT_ID AND cs.OFFERING_ID=co.OFFERING_ID',s)
