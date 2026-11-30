import ast
from pathlib import Path
from unittest import TestCase
from test_phase3_insights import sandbox, principal, PermissionDeniedError

class BusinessRuleError(Exception): pass

def env5c():
    env=sandbox()
    env.update(BusinessRuleError=BusinessRuleError,t=env['object_name'],LIMIT=100)
    source=Path(__file__).resolve().parents[1]/'preview5c.py'
    functions=[x for x in ast.parse(source.read_text()).body if isinstance(x,ast.FunctionDef)]
    exec(compile(ast.Module(body=functions,type_ignores=[]),str(source),'exec'),env)
    return env

def quiz(**kw):
    return dict(dict(quiz_id=1,title='Quiz',kind='GRADED',submitted=5,scored=4,students=3,mean_percent=50,
        band_0_25=1,band_25_50=1,band_50_75=1,band_75_100=1),**kw)

def question(**kw):
    return dict(dict(quiz_id=1,title='Quiz',kind='PRACTICE',question_id=3,question_type='MCQ_SINGLE',responses=4,students=3,mean_percent=60,full_credit=2),**kw)

class Preview5C(TestCase):
    def test_denies_student_before_queries(self):
        e=env5c()
        with self.assertRaises(PermissionDeniedError):e['assessment_report'](principal('STUDENT'),3)
        e['fetch_one'].assert_not_called();e['fetch_all'].assert_not_called()
    def test_denies_unassigned_instructor(self):
        e=env5c();e['fetch_one'].side_effect=[{'offering_id':3},None]
        with self.assertRaises(PermissionDeniedError):e['assessment_report'](principal('INSTRUCTOR'),3)
        e['fetch_all'].assert_not_called()
    def test_assignment_no_roster_is_not_zero_percent(self):
        e=env5c(); r=e['_project_assignments']([dict(assignment_id=1,title='x',kind='GRADED',enrolled=0,submitted=0)])[0]
        self.assertIsNone(r['participation_percent'])
    def test_assignment_rejects_inconsistent_count(self):
        with self.assertRaises(BusinessRuleError):env5c()['_project_assignments']([dict(assignment_id=1,title='x',kind='GRADED',enrolled=1,submitted=2)])
    def test_assignment_rate_and_no_submission(self):
        r=env5c()['_project_assignments']([dict(assignment_id=1,title='x',kind='GRADED',enrolled=4,submitted=1)])[0]
        self.assertEqual((r['no_submission'],r['participation_percent']),(3,25))
    def test_quiz_distribution_and_missing(self):
        r=env5c()['_project_quizzes']([quiz()])[0]
        self.assertEqual(r['bands'],[1,1,1,1]);self.assertEqual(r['awaiting_score'],1)
    def test_quiz_suppresses_small_cohort_not_attempt_count(self):
        r=env5c()['_project_quizzes']([quiz(students=2)])[0]
        self.assertIsNone(r['bands']);self.assertIsNone(r['mean_percent']);self.assertTrue(r['suppressed'])
    def test_inconsistent_bands_rejected(self):
        with self.assertRaises(BusinessRuleError):env5c()['_project_quizzes']([quiz(band_75_100=5)])
    def test_question_full_credit_rate_and_zero(self):
        r=env5c()['_project_questions']([question(mean_percent=0,full_credit=0)])[0]
        self.assertEqual(r['mean_percent'],0);self.assertEqual(r['full_credit_percent'],0)
    def test_question_small_cohort_drops_marks_and_extra_fields(self):
        r=env5c()['_project_questions']([question(students=2,answer_key='secret')])[0]
        self.assertIsNone(r['mean_percent']);self.assertIsNone(r['full_credit_percent']);self.assertNotIn('answer_key',r)
    def test_inconsistent_question_counts(self):
        with self.assertRaises(BusinessRuleError):env5c()['_project_questions']([question(full_credit=5)])
    def test_report_scoped_bounded_and_read_only(self):
        e=env5c();e['fetch_one'].side_effect=[{'offering_id':3},{'ok':1}];e['fetch_all'].side_effect=[[],[quiz()], [question(question_id=i) for i in range(1,102)]]
        r=e['assessment_report'](principal('INSTRUCTOR'),3)
        self.assertEqual(len(r['questions']),100);self.assertTrue(r['truncated']['questions']);self.assertFalse(r['truncated']['quizzes'])
        calls=e['fetch_all'].call_args_list;self.assertEqual(len(calls),3)
        self.assertEqual([c.args[1] for c in calls],[(3,3),(3,),(3,)])
        for c in calls:
            sql=c.args[0];self.assertIn('OFFERING_ID',sql);self.assertIn('FETCH FIRST 101 ROWS ONLY',sql);self.assertNotIn('UPDATE ',sql)
        self.assertIn('COUNT(DISTINCT s.STUDENT_ID)',calls[0].args[0]);self.assertIn('SELECT DISTINCT STUDENT_ID',calls[0].args[0]);self.assertIn('qqg.MAX_MARKS',calls[2].args[0]);self.assertNotIn('QUESTION_TEXT',calls[2].args[0])
    def test_history_uses_snapshot_and_full_iso_week_range(self):
        e=env5c();e['fetch_one'].return_value={'offering_id':3};e['offering_learning_trends'](principal('ADMIN'),3)
        a,b=[c.args[0] for c in e['fetch_all'].call_args_list]
        self.assertIn('FETCH FIRST 26 ROWS ONLY',a);self.assertIn('gq.MAX_MARKS',b);self.assertNotIn('qq.QUESTION_MARKS',b)
    def test_audit_caps_before_activity_join(self):
        e=env5c();e['fetch_one'].return_value={'offering_id':3};e['offering_integrity'](principal('ADMIN'),3)
        sql=e['fetch_all'].call_args.args[0];self.assertLess(sql.index('FETCH FIRST 100 ROWS ONLY'),sql.index('ACTIVITY_LOG'));self.assertIn('qa.ATTEMPT_ID DESC',sql)
