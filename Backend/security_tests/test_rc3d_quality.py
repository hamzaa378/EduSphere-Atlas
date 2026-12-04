"""RC3-D portable quality policy and actual relational query tests."""
from security_tests.test_rc2b_integrity import ADMIN,STUDENT,TEACHER,BANDS,cell
from security_tests import test_rc2b_integrity as baseline
from security_tests.test_rc2c_security import APIRequestFactory,force_authenticate,LMSPrincipal
from unittest import TestCase
from unittest.mock import patch,Mock
from decimal import Decimal
import sqlite3,re,json
from core.exceptions import BusinessRuleError,PermissionDeniedError
from academic_suite import reconciliation as rec,rc3d_quality as q
from academic_suite.phase45_views import PublishedCourseQuality
from quiz import rc3d_item_quality as iq
from quiz.rc3b_views import QuizItemQualityView

MAPPING={'threshold_percent':'60','outcomes':[{'code':'CO1','description':'Use SQL','component_ids':[3,4],'plo_codes':['PO1']}]}

def population(n=10):
    rows=[]
    for i in range(n):
        for cid,score in [(3,80 if i<6 else 40),(4,80 if i<6 else 40)]:
            rows.append(cell(enrollment_id=i+1,student_id=100+i,component_id=cid,weight_percentage=50,marks_obtained=score,published_grade='P' if i<6 else 'F'))
    return rows

def summarize(rows):return {'offering_id':10,'students':rec.summarize(rows,BANDS)}

class QualityTests(TestCase):
    def test_distinct_learners_and_denominator(self):
        rows=population();a=q.quality(summarize(rows),rows,MAPPING);o=a['outcomes'][0]
        self.assertEqual((o['assessed_learners'],o['attained_learners'],o['attainment_percent'],o['coverage_percent']),(10,6,'60.00','100.00'))
        self.assertIsNone(a['grade_distribution']);self.assertNotIn('student_id',json.dumps(a));self.assertNotIn('enrollment_id',json.dumps(a))
    def test_unpublished_and_blocked_excluded(self):
        rows=population();rows[0]['published_grade']=rows[1]['published_grade']=None;rows[2]['mark_id']=None;rows[2]['marks_obtained']=None
        a=q.quality(summarize(rows),rows,MAPPING);self.assertEqual((a['published_reconciled_learners'],a['ready_unpublished_learners'],a['blocked_learners']),(8,1,1));self.assertEqual(a['outcomes'][0]['coverage_percent'],'80.00');self.assertEqual(a['categories'][0]['missing_cells'],1)
    def test_no_imputation_of_missing(self):
        rows=population();rows[0].update(mark_id=None,marks_obtained=None);a=q.quality(summarize(rows),rows,MAPPING);self.assertEqual(a['outcomes'][0]['assessed_learners'],9)
    def test_small_cohort_suppression(self):
        rows=population(4);a=q.quality(summarize(rows),rows,MAPPING);self.assertTrue(a['outcomes'][0]['suppressed']);self.assertIsNone(a['outcomes'][0]['attained_learners']);self.assertIsNone(a['grade_distribution'])
    def test_zero_weight_not_outcome_evidence(self):
        rows=population();
        for row in rows:row['weight_percentage']=100 if row['component_id']==3 else 0
        a=q.quality(summarize(rows),rows,MAPPING);self.assertTrue(a['outcomes'][0]['suppressed'])
    def test_duplicate_learner_denied(self):
        rows=population();rows[0]['student_id']=rows[1]['student_id']=101
        with self.assertRaises(BusinessRuleError):q.quality(summarize(rows),rows,MAPPING)
    def test_duplicate_cell_denied(self):
        rows=population();s=summarize(rows)
        with self.assertRaises(BusinessRuleError):q.quality(s,rows+[rows[0]],MAPPING)
    def test_unmapped_component_denied(self):
        rows=population();mapping={**MAPPING,'outcomes':[{**MAPPING['outcomes'][0],'component_ids':[99]}]}
        with self.assertRaises(BusinessRuleError):q.quality(summarize(rows),rows,mapping)
    def test_student_denied_before_read(self):
        with patch.object(q,'plan') as plan:
            with self.assertRaises(PermissionDeniedError):q.report(STUDENT,10,Mock(),Mock())
            plan.assert_not_called()
    def test_foreign_instructor_denied_before_read(self):
        with patch.object(q,'plan') as plan:
            with self.assertRaises(PermissionDeniedError):q.report(TEACHER,10,Mock(),lambda *_:False)
            plan.assert_not_called()
    def test_stale_mapping_denied(self):
        with patch.object(q,'plan',return_value={'plan':MAPPING,'stale':True}):
            with self.assertRaises(BusinessRuleError):q.report(ADMIN,10,Mock(),Mock())
    def test_plan_revision_changed(self):
        before={'plan':MAPPING,'stale':False,'program_outcomes':[{'code':'PO1','description':'Outcome'}],'component_ids':[3,4],'revision':1,'program_revision':1};rows=population()
        with patch.object(q,'plan',side_effect=[before,{**before,'revision':2}]):
            with self.assertRaises(BusinessRuleError):q.report(ADMIN,10,Mock(),Mock(),lambda *a,**k:(summarize(rows),rows))
    def test_report_revision_binding(self):
        before={'plan':MAPPING,'stale':False,'program_outcomes':[{'code':'PO1','description':'Outcome'}],'component_ids':[3,4],'revision':1,'program_revision':2};rows=population()
        with patch.object(q,'plan',return_value=before):
            a=q.report(ADMIN,10,Mock(),Mock(),lambda *a,**k:(summarize(rows),rows));self.assertEqual((a['plan_revision'],a['program_revision']),(1,2))
    def test_drfs_student_denials(self):
        for view,args in [(PublishedCourseQuality,{'offering_id':1}),(QuizItemQualityView,{'quiz_id':1})]:
            request=APIRequestFactory().get('/');force_authenticate(request,user=STUDENT);self.assertEqual(view.as_view()(request,**args).status_code,403)
    def test_inventory_exact_pairs(self):
        rows=population(1);rows[1]['component_id']=99
        with patch.object(rec,'fetch_all',side_effect=[[{'enrollment_id':1}],[{'component_id':3},{'component_id':4}],rows]):
            with self.assertRaises(BusinessRuleError):rec.collect(ADMIN,10,whole=True)
    def test_whole_roster_limit(self):
        with patch.object(rec,'fetch_all',return_value=[{'enrollment_id':i} for i in range(1,202)]):
            with self.assertRaises(BusinessRuleError):rec.collect(ADMIN,10,whole=True)
    def test_real_reconciliation_whole_query(self):
        f=baseline.SQLFixture();f.setUp()
        try:
            f.db.execute("INSERT INTO COURSE_GRADE VALUES(1,'P')")
            with patch.object(rec,'t',side_effect=lambda x:x),patch.object(rec,'fetch_all',side_effect=f.fetch):
                s,rows=rec.collect(ADMIN,10,whole=True);self.assertEqual(len(rows),2);self.assertTrue(s['students'][0]['ready']);self.assertEqual(s['students'][0]['published_grade'],'P')
        finally:f.tearDown()

FORM=[dict(question_id=1,question_order=1,question_marks=10),dict(question_id=2,question_order=2,question_marks=20)]
def marks(n=10,opposite=False):
    rows=[]
    for i in range(n):
        a=i%5;b=4-a if opposite else a
        for qid,m,score in [(1,10,a),(2,20,b*2)]:rows.append(dict(student_id=i,attempt_id=i+100,final_marks=a+b*2,max_marks=30,question_id=qid,marks_awarded=score,item_max=m))
    return rows
class ItemTests(TestCase):
    def test_perfect_correlation(self):
        r=iq.analyze(FORM,marks());self.assertEqual(r['alpha'],1.0);self.assertEqual(r['items'][0]['item_rest_correlation'],1.0)
    def test_zero_variance_total(self):self.assertIsNone(iq.analyze(FORM,marks(opposite=True))['alpha'])
    def test_small_cohort(self):self.assertEqual(iq.analyze(FORM,marks(9))['items'],[])
    def test_invalid_totals_excluded(self):
        rows=marks(11);rows[0]['final_marks']=5;r=iq.analyze(FORM,rows);self.assertEqual((r['complete_learners'],r['excluded_learners']),(10,1))
    def test_unmatched_form_excluded(self):
        rows=marks(11);rows[0]['question_id']=99;r=iq.analyze(FORM,rows);self.assertEqual(r['excluded_learners'],1)
    def test_missing_question_excluded(self):self.assertEqual(iq.analyze(FORM,marks()[1:])['excluded_learners'],1)
    def test_duplicate_question_excluded(self):
        rows=marks();self.assertEqual(iq.analyze(FORM,rows+[rows[0]])['excluded_learners'],1)
    def test_foreign_instructor_denied(self):
        with patch.object(iq,'get_quiz_context',return_value={'offering_id':10,'question_draw_count':None}),patch.object(iq,'instructor_owns_offering',return_value=False),patch.object(iq,'fetch_all') as f:
            with self.assertRaises(PermissionDeniedError):iq.report(TEACHER,1)
            f.assert_not_called()
    def test_pool_refused(self):
        with patch.object(iq,'get_quiz_context',return_value={'offering_id':10,'question_draw_count':2}):
            with self.assertRaises(BusinessRuleError):iq.report(ADMIN,1)
    def test_real_released_latest_scoped_query(self):
        db=sqlite3.connect(':memory:');db.row_factory=sqlite3.Row
        try:
            db.executescript('''CREATE TABLE QUIZ_QUESTION(QUIZ_ID,QUESTION_ID,QUESTION_ORDER,QUESTION_MARKS);CREATE TABLE QUIZ_ATTEMPT(QUIZ_ID,STUDENT_ID,ATTEMPT_ID,ATTEMPT_NO,SUBMITTED_AT);CREATE TABLE QUIZ_GRADING(ATTEMPT_ID,GRADING_ID,FINAL_MARKS,MAX_MARKS,GRADING_STATUS,RELEASED_AT);CREATE TABLE QUIZ_QUESTION_GRADE(GRADING_ID,QUESTION_ID,MARKS_AWARDED,MAX_MARKS);CREATE TABLE ENROLLMENT(STUDENT_ID,OFFERING_ID,ENROLLMENT_STATUS);INSERT INTO QUIZ_QUESTION VALUES(1,1,1,10),(1,2,2,20);''')
            for i in range(11):
                db.execute('INSERT INTO ENROLLMENT VALUES(?,?,?)',(i,10 if i<10 else 11,'ENROLLED'))
                for j,status,date in [(1,'RELEASED','2025-01-01'),(2,'REVIEWED','2025-01-01'),(3,'RELEASED','2027-01-01')]:
                    aid=i*10+j;score=i%5 if j==1 else 10
                    db.execute('INSERT INTO QUIZ_ATTEMPT VALUES(?,?,?,?,?)',(1,i,aid,j,'2025-01-01'));db.execute('INSERT INTO QUIZ_GRADING VALUES(?,?,?,?,?,?)',(aid,aid,3*score,30,status,date));db.executemany('INSERT INTO QUIZ_QUESTION_GRADE VALUES(?,?,?,?)',[(aid,1,score,10),(aid,2,score*2,20)])
            def fetch(sql,args):return [{k.lower():v for k,v in dict(x).items()} for x in db.execute(re.sub(r'FETCH FIRST (\d+) ROWS ONLY',r'LIMIT \1',sql).replace('SYSTIMESTAMP',"'2026-01-01'"),args)]
            with patch.object(iq,'t',side_effect=lambda x:x),patch.object(iq,'get_quiz_context',return_value={'offering_id':10,'question_draw_count':None}),patch.object(iq,'fetch_all',side_effect=fetch):
                r=iq.report(ADMIN,1);self.assertEqual(r['complete_learners'],10);self.assertEqual(r['alpha'],1.0);self.assertEqual(r['items'][0]['mean_percent'],20)
        finally:db.close()

from academic_suite import rc3d_grade_compare as gc
from academic_suite.views import GradeComparison
from core.exceptions import ValidationError
class GradeComparisonTests(TestCase):
    def payload(self,body):return {'csv':'enrollment_id,component_id,marks_obtained\n'+body}
    def compare(self,body,rows=None):
        rows=population() if rows is None else rows
        return gc.compare(ADMIN,10,self.payload(body),Mock(),lambda *a,**k:(summarize(rows),rows))
    def test_exact_match_and_difference(self):self.assertEqual([r['status'] for r in self.compare('1,3,80.00\n1,4,81')['rows']],['MATCH','DIFFERENT'])
    def test_over_maximum(self):self.assertEqual(self.compare('1,3,101')['rows'][0]['status'],'OVER_MAXIMUM')
    def test_missing_not_zero(self):
        rows=population();rows[0].update(mark_id=None,marks_obtained=None)
        self.assertEqual(self.compare('1,3,0',rows)['rows'][0]['status'],'MISSING_OFFICIAL_MARK')
    def test_foreign_record_rejects_entire_batch(self):
        with self.assertRaises(ValidationError):self.compare('1,3,80\n999,4,81')
    def test_invalid_csv(self):
        for body in ('1,3,NaN','1,3,=1','1,3,-1','1,3,1.001','1,3,1\n1,3,2','0,3,1','1,3,1,2','1,3,"1'):
            with self.subTest(body=body),self.assertRaises(ValidationError):gc.parse_csv(self.payload(body))
    def test_student_denied(self):
        collector=Mock()
        with self.assertRaises(PermissionDeniedError):gc.compare(STUDENT,10,self.payload('1,3,80'),Mock(),collector)
        collector.assert_not_called()
    def test_actual_post_permission(self):
        request=APIRequestFactory().post('/',self.payload('1,3,80'),format='json');force_authenticate(request,user=STUDENT);self.assertEqual(GradeComparison.as_view()(request,offering_id=1).status_code,403)
