import ast
import sqlite3
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from unittest import TestCase
from test_phase3_insights import sandbox, principal, PermissionDeniedError
from test_preview5c import BusinessRuleError


def env7e():
    env = sandbox()
    env.update(BusinessRuleError=BusinessRuleError,t=env['object_name'])
    path = Path(__file__).resolve().parents[1] / 'preview7e.py'
    functions = [n for n in ast.parse(path.read_text()).body if isinstance(n,ast.FunctionDef)]
    exec(compile(ast.Module(body=functions,type_ignores=[]),str(path),'exec'),env)
    return env


def row(**kwargs):
    return dict(dict(bucket='python',kind='PRACTICE',versions=6,learners=3,graded=3,compile_error=2,unclassified=1),**kwargs)


class Preview7E(TestCase):
    def test_permission_before_reads(self):
        e=env7e()
        with self.assertRaises(PermissionDeniedError): e['programming_report'](principal('STUDENT'),2)
        e['fetch_one'].assert_not_called();e['fetch_all'].assert_not_called()

    def test_unassigned_instructor(self):
        e=env7e();e['fetch_one'].side_effect=[{'offering_id':2},None]
        with self.assertRaises(PermissionDeniedError): e['programming_report'](principal('INSTRUCTOR'),2)
        e['fetch_all'].assert_not_called()

    def test_recorded_denominator(self):
        r=env7e()['_outcomes']([row()], 'language',100)[0]
        self.assertEqual(r['compile_error_percent'],40)
        self.assertEqual(r['unclassified'],1)
        self.assertFalse(r['suppressed'])

    def test_small_group_hides_counts_even_many_versions(self):
        r=env7e()['_outcomes']([row(learners=2,source='secret')], 'language',100)[0]
        self.assertEqual(r['versions'],6)
        self.assertTrue(r['suppressed'])
        for k in ('graded','compile_error','unclassified','compile_error_percent'):self.assertIsNone(r[k])
        self.assertNotIn('source',r)

    def test_unknown_only_and_zero_error_are_distinct(self):
        project=env7e()['_outcomes']
        a,b=project([row(graded=0,compile_error=0,unclassified=6),row(graded=6,compile_error=0,unclassified=0)],'language',100)
        self.assertIsNone(a['compile_error_percent']);self.assertEqual(b['compile_error_percent'],0)

    def test_numeric_and_partition_validation(self):
        project=env7e()['_outcomes']
        for kwargs in ({'graded':True},{'compile_error':Decimal('1.5')},{'versions':float('inf')},{'learners':7},{'learners':0},{'versions':5},{'kind':'OTHER'},{'graded':-1}):
            with self.subTest(kwargs=kwargs),self.assertRaises(BusinessRuleError):project([row(**kwargs)],'language',100)
        self.assertEqual(project([row(versions=Decimal('6'))],'language',100)[0]['versions'],6)

    def test_report_bounds_and_sql_scope(self):
        e=env7e();e['fetch_one'].return_value={'offering_id':2};e['fetch_all'].side_effect=[[row(bucket=str(i)) for i in range(27)],[row(bucket=str(i)) for i in range(101)]]
        r=e['programming_report'](principal('ADMIN'),2)
        self.assertEqual((len(r['weekly']),len(r['languages'])),(26,100));self.assertEqual(r['truncated'],{'weekly':True,'languages':True})
        for (call,limit) in zip(e['fetch_all'].call_args_list,[27,101]):
            sql,params=call.args;self.assertEqual(params,(2,));self.assertIn(f'FETCH FIRST {limit} ROWS ONLY',sql)
            for token in ('COALESCE(gs.OFFERING_ID,a.OFFERING_ID)=?','SUBMISSION_KIND=\'CODE\'','SUBMISSION_STATUS IN','COUNT(DISTINCT STUDENT_ID)',"INTERVAL '84' DAY",'SUBMITTED_AT<=LOCALTIMESTAMP'):self.assertIn(token,sql)
            for token in ('AUTO_FEEDBACK','SUBMISSION_TEXT','AUTO_MARKS','UPDATE ','DELETE '):self.assertNotIn(token,sql)

    def test_weekly_and_summary_valid_score_predicates(self):
        e=env7e();e['fetch_one'].return_value={'offering_id':2};e['offering_learning_trends'](principal('ADMIN'),2)
        weekly,question=[c.args[0] for c in e['fetch_all'].call_args_list]
        self.assertIn('COUNT(DISTINCT CASE WHEN g.MAX_MARKS>0 AND g.FINAL_MARKS BETWEEN 0 AND g.MAX_MARKS THEN qa.ATTEMPT_ID END)',weekly)
        self.assertIn("g.GRADING_STATUS IN ('AUTO_GRADED','REVIEWED','RELEASED')",weekly)
        self.assertIn('gq.MAX_MARKS>0 AND gq.MARKS_AWARDED BETWEEN 0 AND gq.MAX_MARKS',question)
        e['offering_analytics'](principal('ADMIN'),2)
        summary=e['fetch_one'].call_args_list[-2].args[0]
        self.assertIn('qa.SUBMITTED_AT IS NOT NULL AND g.MAX_MARKS>0 AND g.FINAL_MARKS BETWEEN 0 AND g.MAX_MARKS',summary)

    def test_sql_fixture_real_aggregation(self):
        # Only adapt Oracle clock/week and row limit syntax; retain scope and aggregates.
        db=sqlite3.connect(':memory:');self.addCleanup(db.close)
        db.row_factory=sqlite3.Row
        db.create_function('TO_CHAR',2,lambda date,fmt:datetime.fromisoformat(date).strftime('%G-%V'))
        db.executescript('''CREATE TABLE ASSIGNMENT (ASSIGNMENT_ID INT,OFFERING_ID INT,COMPONENT_ID INT);
            CREATE TABLE ASSESSMENT_COMPONENT (COMPONENT_ID INT,SCHEME_ID INT);
            CREATE TABLE GRADING_SCHEME (SCHEME_ID INT,OFFERING_ID INT);
            CREATE TABLE ASSIGNMENT_SUBMISSION (ASSIGNMENT_ID INT,STUDENT_ID INT,SUBMITTED_AT TEXT,SOURCE_LANGUAGE TEXT,JUDGE_STATUS TEXT,SUBMISSION_KIND TEXT,SUBMISSION_STATUS TEXT);
            INSERT INTO ASSIGNMENT VALUES(1,2,NULL),(2,3,NULL),(3,3,9);
            INSERT INTO ASSESSMENT_COMPONENT VALUES(9,5); INSERT INTO GRADING_SCHEME VALUES(5,2);''')
        items=[(1,1,'2026-11-30','Python','GRADED','CODE','SUBMITTED'),(1,2,'2026-11-30','python','COMPILE_ERROR','CODE','LATE'),(1,3,'2026-11-30','python',None,'CODE','RETURNED'),(1,1,'2026-11-30','python','GRADED','CODE','GRADED'),(1,4,'2026-11-30','python','COMPILE_ERROR','CODE','DRAFT'),(2,5,'2026-11-30','python','COMPILE_ERROR','CODE','SUBMITTED'),(1,5,'2026-08-01','python','COMPILE_ERROR','CODE','SUBMITTED'),(1,5,'2026-12-02','python','COMPILE_ERROR','CODE','SUBMITTED'),(1,5,'2026-11-30','python','COMPILE_ERROR','TEXT','SUBMITTED'),(3,1,'2026-11-30','java','GRADED','CODE','SUBMITTED')]
        db.executemany('INSERT INTO ASSIGNMENT_SUBMISSION VALUES(?,?,?,?,?,?,?)',items)
        import re
        def query(sql,params):
            sql=sql.replace('EDUSPHERE_OWNER.','').replace("LOCALTIMESTAMP-INTERVAL '84' DAY", "'2026-09-08'").replace('LOCALTIMESTAMP',"'2026-12-01'")
            sql=re.sub(r'FETCH FIRST (\d+) ROWS ONLY',r'LIMIT \1',sql)
            return [{k.lower():v for k,v in dict(r).items()} for r in db.execute(sql,params)]
        e=env7e();e['fetch_one'].return_value={'offering_id':2};e['fetch_all'].side_effect=query
        report=e['programming_report'](principal('ADMIN'),2)
        java,python=report['languages']
        self.assertTrue(java['suppressed']);self.assertEqual(java['kind'],'GRADED');self.assertEqual(java['versions'],1)
        self.assertEqual((python['versions'],python['graded'],python['compile_error'],python['unclassified']),(4,2,1,1))
        self.assertEqual(python['compile_error_percent'],33.33)
        self.assertEqual(sum(r['versions'] for r in report['weekly']),5)

    def test_private_history_requires_student_and_enrollment(self):
        e=env7e()
        for role in ('ADMIN','INSTRUCTOR'):
            with self.assertRaises(PermissionDeniedError): e['private_practice_history'](principal(role),2)
        e['fetch_one'].assert_not_called()
        e['fetch_one'].side_effect=[{'offering_id':2},None]
        with self.assertRaises(PermissionDeniedError):e['private_practice_history'](principal('STUDENT'),2)
        e['fetch_all'].assert_not_called()

    def test_private_history_visibility_and_missing_scores(self):
        e=env7e();e['fetch_one'].side_effect=[{'offering_id':2},{'ok':1}]
        e['fetch_all'].return_value=[dict(week_key='2026-45',visible_attempts=2,scored=0,mean_percent=None,best_percent=None),dict(week_key='2026-46',visible_attempts=3,scored=3,mean_percent=20,best_percent=60,student_id=7)]
        result=e['private_practice_history'](principal('STUDENT'),2)
        sql,params=e['fetch_all'].call_args.args
        self.assertEqual(params,(2,7))
        for token in ('qa.STUDENT_ID=?','q.COMPONENT_ID IS NULL',"q.ALLOW_MARK_VIEW='Y'","g.GRADING_STATUS='RELEASED'",'q.CLOSE_AT<=LOCALTIMESTAMP','g.FINAL_MARKS BETWEEN 0 AND g.MAX_MARKS','FETCH FIRST 14 ROWS ONLY'):self.assertIn(token,sql)
        self.assertIsNone(result['rows'][0]['mean_percent']);self.assertEqual(result['rows'][1]['mean_percent'],20)
        self.assertNotIn('student_id',str(result));self.assertFalse(result['truncated'])

    def test_private_history_rejects_bad_counts_or_invalid_means(self):
        e=env7e();e['fetch_one'].return_value={'offering_id':2}
        for fields in (dict(scored=3),dict(scored=Decimal('1.5')),dict(mean_percent=80,best_percent=60),dict(mean_percent=None),dict(mean_percent=float('nan'))):
            e['fetch_all'].return_value=[dict(dict(week_key='2026-45',visible_attempts=2,scored=2,mean_percent=50,best_percent=60),**fields)]
            with self.subTest(fields=fields),self.assertRaises(BusinessRuleError):e['private_practice_history'](principal('STUDENT'),2)

    def test_private_history_bound_and_valid_zero(self):
        e=env7e();e['fetch_one'].return_value={'offering_id':2}
        e['fetch_all'].return_value=[dict(week_key=str(i),visible_attempts=1,scored=1,mean_percent=0,best_percent=0) for i in range(14)]
        r=e['private_practice_history'](principal('STUDENT'),2)
        self.assertEqual(len(r['rows']),13);self.assertTrue(r['truncated']);self.assertEqual(r['rows'][0]['mean_percent'],0)

    def test_topic_coverage_sentinel_and_score_bounds(self):
        e=env7e();e['fetch_one'].return_value={'offering_id':2}
        e['fetch_all'].return_value=[dict(topic=str(i),week_key='2026-45',kind='PRACTICE',response_count=3,student_count=3,mean_percent=50) for i in range(250)]
        r=e['offering_topic_trajectory'](principal('ADMIN'),2)
        self.assertFalse(r['truncated']);self.assertEqual(len(r['rows']),250)
        self.assertIn('FETCH FIRST 251 ROWS ONLY',e['fetch_all'].call_args.args[0])
        self.assertIn('qqg.MAX_MARKS>0 AND qqg.MARKS_AWARDED BETWEEN 0 AND qqg.MAX_MARKS',e['fetch_all'].call_args.args[0])
        e['fetch_all'].return_value.append(dict(topic='overflow',week_key='2026-45',kind='PRACTICE',response_count=3,student_count=3,mean_percent=50))
        r=e['offering_topic_trajectory'](principal('ADMIN'),2)
        self.assertTrue(r['truncated']);self.assertEqual(len(r['rows']),250)
        e['fetch_all'].return_value=[];e['offering_topic_mastery'](principal('ADMIN'),2)
        self.assertIn('qqg.MAX_MARKS>0 AND qqg.MARKS_AWARDED BETWEEN 0 AND qqg.MAX_MARKS',e['fetch_all'].call_args.args[0])
