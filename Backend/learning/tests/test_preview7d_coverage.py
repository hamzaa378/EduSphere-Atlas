from unittest import TestCase
from unittest.mock import patch
from test_phase18_learning_contracts import svc, STUDENT, TEACHER
from learning.readiness import summarize_path, locked_modules

class Coverage(TestCase):
    def test_overflow_parent_cannot_unlock_later_module(self):
        modules=[{'module_id':3,'prerequisite_module_id':None},{'module_id':1,'prerequisite_module_id':3},{'module_id':2,'prerequisite_module_id':1}]
        lessons=[{'lesson_id':i,'module_id':m,'body':'secret','resource_path':'/private'} for i,m in [(1,1),(2,2),(3,3),(4,3)]]
        with patch.object(svc,'MAX_LESSONS',3),patch.object(svc,'_offering_access',return_value=12),patch.object(svc,'fetch_all',side_effect=[modules,lessons,[{'lesson_id':3},{'lesson_id':1}]]) as query:
            result=svc.path(STUDENT,12)
        self.assertTrue(result['lessons_truncated']);self.assertFalse(result['modules_truncated']);self.assertEqual(result['total_lessons'],3)
        self.assertIn('FETCH FIRST 4 ROWS ONLY',query.call_args_list[1].args[0]);self.assertTrue(modules[0]['lessons_truncated'])
        self.assertTrue(modules[1]['locked']);self.assertTrue(modules[2]['locked']);self.assertEqual(modules[2]['lessons'][0]['body'],'')
    def test_complete_parent_before_boundary_remains_available(self):
        modules=[{'module_id':1,'prerequisite_module_id':None},{'module_id':2,'prerequisite_module_id':1}]
        lessons=[{'lesson_id':i,'module_id':m,'body':'content'} for i,m in [(1,1),(2,2),(3,2)]]
        with patch.object(svc,'MAX_LESSONS',2),patch.object(svc,'_offering_access',return_value=12),patch.object(svc,'fetch_all',side_effect=[modules,lessons,[{'lesson_id':1}]]):
            result=svc.path(STUDENT,12)
        self.assertFalse(result['modules'][1]['locked']);self.assertTrue(result['modules'][1]['lessons_truncated'])
    def test_module_sentinel_not_returned_or_queried(self):
        modules=[{'module_id':i,'prerequisite_module_id':None} for i in range(1,4)]
        with patch.object(svc,'MAX_MODULES',2),patch.object(svc,'_offering_access',return_value=12),patch.object(svc,'fetch_all',side_effect=[modules,[]]) as query:
            result=svc.path(TEACHER,12)
        self.assertTrue(result['modules_truncated']);self.assertEqual(len(result['modules']),2);self.assertEqual(query.call_args.args[1],(1,2))
    def test_exact_bounds_not_truncated(self):
        with patch.object(svc,'MAX_MODULES',1),patch.object(svc,'MAX_LESSONS',1),patch.object(svc,'_offering_access',return_value=12),patch.object(svc,'fetch_all',side_effect=[[{'module_id':1}],[{'module_id':1,'lesson_id':1}]]):
            result=svc.path(TEACHER,12)
        self.assertFalse(result['modules_truncated']);self.assertFalse(result['lessons_truncated'])
    def test_readiness_flags_draft_and_incomplete_prerequisite(self):
        modules=[{'module_id':1,'status':'DRAFT','sort_order':20,'lessons_truncated':True,'lessons':[]},{'module_id':2,'status':'PUBLISHED','sort_order':10,'prerequisite_module_id':1,'lessons':[]}]
        result=summarize_path({'offering_id':12,'modules':modules,'lessons_truncated':True})
        self.assertTrue(result['truncated']);self.assertTrue(any('draft prerequisite' in i for i in result['modules'][1]['issues']));self.assertTrue(any('not earlier' in i for i in result['modules'][1]['issues']));self.assertTrue(any('incomplete' in i for i in result['modules'][1]['issues']))
    def test_empty_path_has_explicit_complete_coverage(self):
        with patch.object(svc,'_offering_access',return_value=12),patch.object(svc,'fetch_all',return_value=[]): result=svc.path(STUDENT,12)
        self.assertFalse(result['modules_truncated']);self.assertFalse(result['lessons_truncated'])
