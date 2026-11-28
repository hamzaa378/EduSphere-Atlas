import ast
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock

class Denied(Exception): pass
class Invalid(Exception): pass
ROOT=Path(__file__).resolve().parents[3]

def sandbox():
    tree=ast.parse((ROOT/'Backend/insights/phase55_tasks.py').read_text())
    env=dict(PermissionDeniedError=Denied,ValidationError=Invalid,fetch_all=Mock(return_value=[]),object_name=lambda t:'EDUSPHERE_OWNER.'+t)
    exec(compile(ast.Module(body=[x for x in tree.body if isinstance(x,ast.FunctionDef)],type_ignores=[]),'tasks','exec'),env)
    return env

def event(kind,n):return {'id':f'{kind}:{n}','kind':kind,'title':'Activity','offering_id':4}
def student():return SimpleNamespace(role='STUDENT',student_id=8)

class Tasks(TestCase):
    def setUp(self): self.env=sandbox();self.call=self.env['enrich_student_schedule'];self.query=self.env['fetch_all']
    def test_other_role_denied(self):
        with self.assertRaises(Denied):self.call(SimpleNamespace(role='ADMIN',student_id=8),{'events':[]})
        self.query.assert_not_called()
    def test_exam_no_query(self):
        self.assertEqual(self.call(student(),{'events':[event('EXAM',3)]})['events'][0]['progress'],'SCHEDULE_ONLY');self.query.assert_not_called()
    def test_two_bound_queries(self):
        events=[event('ASSIGNMENT',2),event('QUIZ_OPEN',5),event('QUIZ_CLOSE',5),event('EXAM',6)]
        self.query.side_effect=[[{'activity_id':2,'has_submitted':1,'has_open':1}],[{'activity_id':5,'has_submitted':0,'has_open':1}]]
        out=self.call(student(),{'events':events,'truncated':True})
        self.assertEqual([e['progress'] for e in out['events']],['SUBMISSION_RECORDED','STARTED_OR_DRAFT','STARTED_OR_DRAFT','SCHEDULE_ONLY'])
        self.assertEqual([c.args[1] for c in self.query.call_args_list],[(8,2),(8,5)])
        self.assertTrue(out['truncated']);self.assertNotIn('progress',events[0])
        for c in self.query.call_args_list:
            self.assertIn('STUDENT_ID=?',c.args[0]);self.assertNotIn('FEEDBACK',c.args[0]);self.assertNotIn('RESPONSE_TEXT',c.args[0])
    def test_none(self): self.assertEqual(self.call(student(),{'events':[event('ASSIGNMENT',2)]})['events'][0]['progress'],'NO_SUBMISSION_RECORDED')
    def test_draft(self):
        self.query.return_value=[{'activity_id':2,'has_submitted':0,'has_open':1}]
        self.assertEqual(self.call(student(),{'events':[event('ASSIGNMENT',2)]})['events'][0]['progress'],'STARTED_OR_DRAFT')
    def test_foreign_row(self):
        self.query.return_value=[{'activity_id':9,'has_submitted':0,'has_open':1}]
        with self.assertRaises(Invalid):self.call(student(),{'events':[event('ASSIGNMENT',2)]})
    def test_duplicate_row(self):
        self.query.return_value=[{'activity_id':2,'has_submitted':1,'has_open':0}]*2
        with self.assertRaises(Invalid):self.call(student(),{'events':[event('ASSIGNMENT',2)]})
    def test_bad_status(self):
        self.query.return_value=[{'activity_id':2,'has_submitted':2,'has_open':0}]
        with self.assertRaises(Invalid):self.call(student(),{'events':[event('ASSIGNMENT',2)]})
    def test_bad_id(self):
        for value in ['0','2 OR 1=1','-4','2147483648']:
            with self.assertRaises(Invalid):self.call(student(),{'events':[event('ASSIGNMENT',value)]})
        self.query.assert_not_called()
    def test_bound(self):
        with self.assertRaises(Invalid):self.call(student(),{'events':[event('ASSIGNMENT',2)]*251})
    def test_sorted_deduplicated_ids(self):
        self.call(student(),{'events':[event('ASSIGNMENT',4),event('ASSIGNMENT',1),event('ASSIGNMENT',4)]})
        self.assertEqual(self.query.call_args.args[1],(8,1,4))
    def test_endpoint_scope(self):
        s=(ROOT/'Backend/insights/views.py').read_text()
        self.assertIn("request.user.role == 'STUDENT' and offering in (None, '')",s);self.assertIn('enrich_student_schedule(request.user, report)',s)
    def test_truncation_sentinels(self):
        s=(ROOT/'Backend/insights/services.py').read_text()
        self.assertIn('FETCH FIRST 101 ROWS ONLY',s);self.assertEqual(s.count('FETCH FIRST 151 ROWS ONLY'),3)
        self.assertIn('truncated or len(events) > MAX_SCHEDULE_ITEMS',s)
