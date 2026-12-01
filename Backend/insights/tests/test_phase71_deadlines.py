from unittest import TestCase
from datetime import datetime
from test_phase3_insights import sandbox as schedule_sandbox,principal
from test_phase64_productivity import sandbox, user, activity

class DeadlineTests(TestCase):
    def setup_calendar(self,enabled=True,role='STUDENT'):
        e=schedule_sandbox();e['settings'].EDU69_INSTITUTIONAL_ENABLED=enabled;e['_course_ids']=lambda *a:[4]
        e['fetch_all'].side_effect=[[dict(assignment_id=1,assignment_title='Work',due_date=datetime(2026,12,20),class_due_date=datetime(2026,12,1),offering_id=4,course_rank=1,course_code='CS1',is_practice='N')],[],[]]
        return e,e['schedule'](principal(role))
    def test_student_join(self):
        e,r=self.setup_calendar();sql,params=e['fetch_all'].call_args_list[0].args
        self.assertEqual(params,(7,4));self.assertIn('STUDENT_ID=?',sql);self.assertIn('GREATEST(a.DUE_DATE,NVL(dx.GRANT_DUE,a.DUE_DATE)) BETWEEN',sql);self.assertIn('ORDER BY GREATEST',sql);self.assertTrue(r['events'][0]['individual_extension']);self.assertEqual(r['events'][0]['at'][:10],'2026-12-20')
    def test_disabled(self):
        e,r=self.setup_calendar(False);self.assertNotIn('EDU68_EXTENSION',e['fetch_all'].call_args_list[0].args[0]);self.assertNotIn('individual_extension',r['events'][0])
    def test_staff(self):
        e,r=self.setup_calendar(True,'INSTRUCTOR');self.assertNotIn('EDU68_EXTENSION',e['fetch_all'].call_args_list[0].args[0]);self.assertEqual(e['fetch_all'].call_args_list[0].args[1],(4,))
    def test_history_before_filter_and_paging(self):
        e=sandbox('Backend/insights/phase64_productivity.py');e['fetch_all'].return_value=[dict(activity(1),class_deadline='2025-12-31')]
        r=e['historical_tasks'](user(),90,'ALL','ALL',0,extensions_enabled=True);sql,p=e['fetch_all'].call_args.args
        self.assertEqual(p,(8,8,8,90,8,8,8,90,8,0));self.assertIn('GREATEST(a.DUE_DATE,NVL(dx.GRANT_DUE,a.DUE_DATE))<LOCALTIMESTAMP',sql);self.assertIn('ORDER BY DEADLINE DESC',sql);self.assertTrue(r['items'][0]['individual_extension'])
    def test_quiz_no_join(self):
        e=sandbox('Backend/insights/phase64_productivity.py');e['historical_tasks'](user(),90,'QUIZ',extensions_enabled=True);sql,p=e['fetch_all'].call_args.args;self.assertNotIn('EDU68_EXTENSION',sql);self.assertEqual(p,(8,8,90,8,0))
    def test_recommendations(self):
        e=schedule_sandbox();e['settings'].EDU69_INSTITUTIONAL_ENABLED=True;e['_course_ids']=lambda *a:[4];e['MAX_RECOMMENDED_COURSES']=5;e['MAX_RECOMMENDATIONS']=20;e['fetch_all'].side_effect=[[],[]]
        e['practice_recommendations'](principal('STUDENT'));sql,p=e['fetch_all'].call_args_list[1].args;self.assertEqual(p,(7,7,4));self.assertIn('EDU68_EXTENSION',sql);self.assertIn('GREATEST(a.DUE_DATE,NVL(dx.GRANT_DUE,a.DUE_DATE)) >= LOCALTIMESTAMP',sql)

    def test_stage34_latest_revision(self):
        e=schedule_sandbox();e['settings'].EDU69_INSTITUTIONAL_ENABLED=True;e['settings'].EDU75_FINAL_WORKFLOWS_ENABLED=True;e['_course_ids']=lambda *a:[4];e['fetch_all'].side_effect=[[],[],[]]
        e['schedule'](principal('STUDENT'));self.assertIn("GRANT_STATE='GRANTED'",e['fetch_all'].call_args_list[0].args[0]);self.assertIn('LAST ORDER BY REVISION',e['fetch_all'].call_args_list[0].args[0])
        e=sandbox('Backend/insights/phase64_productivity.py');e['historical_tasks'](user(),90,'ASSIGNMENT',extensions_enabled=True,revocations_enabled=True);self.assertIn("GRANT_STATE='GRANTED'",e['fetch_all'].call_args.args[0])
