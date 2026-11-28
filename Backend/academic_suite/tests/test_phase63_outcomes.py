import copy,json,unittest
from types import SimpleNamespace
from pathlib import Path
from academic_suite.phase63_outcomes import program_report
from core.exceptions import BusinessRuleError,ValidationError,PermissionDeniedError,NotFoundError
ADMIN=SimpleNamespace(role='ADMIN',is_authenticated=True)
P=json.dumps({'outcomes':[{'code':'PLO1','description':'Analysis'},{'code':'PLO2','description':'Design'}]})
def course(*ids):
    return json.dumps({'threshold_percent':50,'outcomes':[{'code':'CLO1','description':'First','component_ids':list(ids),'plo_codes':['PLO1']},{'code':'CLO2','description':'Second','component_ids':list(ids),'plo_codes':['PLO1','PLO2']}]})
def row(**kw):
    return dict({'program_id':1,'program_revision':2,'program_json':P,'offering_id':3,'semester_id':4,'course_code':'CS101','section_code':'A','course_json':course(5),'course_revision':1,'linked_program_id':1,'linked_program_revision':2,'component_id':5,'expected_count':10,'valid_count':8,'achieved_count':6},**kw)
def report(rows,threshold=60):return program_report(ADMIN,1,4,{'threshold_percent':threshold},lambda p,t,h:rows)
class ProgramReportTests(unittest.TestCase):
    def test_deduplicated(self):
        r=report([row()]);self.assertEqual(r['current_offerings'],1);self.assertEqual(r['outcomes'][0]['mapped_components'],1);self.assertEqual(r['outcomes'][0]['expected_observations'],10);self.assertEqual(r['outcomes'][0]['attainment_percent'],'75.00')
    def test_weighted_not_average(self):
        r=report([row(),row(offering_id=6,component_id=7,course_json=course(7),expected_count=20,valid_count=20,achieved_count=10)]);self.assertEqual(r['outcomes'][0]['attainment_percent'],'57.14');self.assertEqual(r['outcomes'][0]['coverage_percent'],'93.33')
    def test_small_suppressed(self):
        r=report([row(valid_count=4,achieved_count=3)]);self.assertTrue(r['outcomes'][0]['suppressed']);self.assertIsNone(r['outcomes'][0]['attained_observations']);self.assertIsNone(r['outcomes'][0]['coverage_percent'])
    def test_mixed_small(self):
        r=report([row(),row(offering_id=6,component_id=7,course_json=course(7),expected_count=4,valid_count=4,achieved_count=4)]);self.assertTrue(r['outcomes'][0]['suppressed'])
    def test_stale(self):
        r=report([row(linked_program_revision=1)]);self.assertEqual(r['offerings'][0]['status'],'STALE_PLAN');self.assertEqual(r['outcomes'][0]['expected_observations'],0);self.assertIsNone(r['outcomes'][0]['attainment_percent'])
    def test_deleted_component(self):self.assertEqual(report([row(course_json=course(999))])['offerings'][0]['status'],'INVALID_MAPPING')
    def test_invalid_json(self):
        self.assertEqual(report([row(course_json='{')])['offerings'][0]['status'],'INVALID_MAPPING')
        with self.assertRaises(BusinessRuleError):report([row(program_json='{')])
    def test_no_course_plan(self):self.assertEqual(report([row(course_json=None,course_revision=None)])['offerings'][0]['status'],'NO_COURSE_PLAN')
    def test_no_program(self):
        r=report([row(program_json=None,program_revision=None,course_json=None)]);self.assertEqual(r['offerings'][0]['status'],'NO_PROGRAM_PLAN');self.assertEqual(r['outcomes'],[])
    def test_empty(self):self.assertEqual(report([row(offering_id=None)])['offerings'],[])
    def test_no_program_record(self):
        with self.assertRaises(NotFoundError):report([])
    def test_scope_and_duplicates(self):
        for rows in ([row(program_id=2)],[row(semester_id=99)],[row(),row()],[row(component_id=None),row()]):
            with self.assertRaises(BusinessRuleError):report(rows)
    def test_bad_counts(self):
        for fields in ({'valid_count':11},{'achieved_count':9},{'valid_count':True},{'valid_count':7.5}):
            with self.assertRaises(BusinessRuleError):report([row(**fields)])
    def test_bound(self):
        with self.assertRaises(BusinessRuleError):report([row()]*2001)
    def test_authorization(self):
        with self.assertRaises(PermissionDeniedError):program_report(SimpleNamespace(role='INSTRUCTOR',is_authenticated=True),1,4,{'threshold_percent':60},lambda *a:self.fail('queried unauthorized inventory'))
    def test_threshold(self):
        for threshold in (0,101,True,'NaN'):
            with self.assertRaises(ValidationError):report([row()],threshold)
        def inv(p,t,h):self.assertEqual((p,t,str(h)),(1,4,'70'));return [row()]
        self.assertEqual(program_report(ADMIN,1,4,{'threshold_percent':70},inv)['threshold_percent'],'70')
    def test_projection(self):
        r=report([row(student_id=99,answer='secret')]);self.assertNotIn('student_id',str(r));self.assertNotIn('secret',str(r))
    def test_source(self):
        root=Path(__file__).resolve().parents[1];sql=(root/'phase63_repository.py').read_text();self.assertIn('(term,pid,threshold,pid)',sql);self.assertIn("m.COMPONENT_ID=ac.COMPONENT_ID",sql);self.assertIn('outcome-report/',(root/'urls.py').read_text())
