"""Phase 18 offline permission/validation/snapshot contract checks; no Oracle required."""
import importlib.util
from pathlib import Path
from contextlib import nullcontext
from unittest.mock import patch
import sys
import types
import unittest

BACKEND=Path(__file__).resolve().parents[2]

class ValidationError(Exception): pass
class PermissionDeniedError(Exception): pass
class NotFoundError(Exception): pass
class BusinessRuleError(Exception): pass

for name in ('database','database.query','database.connection','database.schema','core','core.exceptions'):
    sys.modules.setdefault(name,types.ModuleType(name))
query=sys.modules['database.query']
query.fetch_one=lambda *args,**kwargs:None
query.fetch_all=lambda *args,**kwargs:[]
query.execute=lambda *args,**kwargs:1
sys.modules['database.connection'].oracle_transaction=lambda: nullcontext()
sys.modules['database.schema'].object_name=lambda name:name
for klass in (ValidationError,PermissionDeniedError,NotFoundError,BusinessRuleError):
    setattr(sys.modules['core.exceptions'],klass.__name__,klass)
spec=importlib.util.spec_from_file_location('p18services',BACKEND/'learning'/'services.py')
svc=importlib.util.module_from_spec(spec)
spec.loader.exec_module(svc)

class User:
    def __init__(self,role,student_id=None,instructor_id=None):
        self.role=role;self.user_id=17;self.student_id=student_id;self.instructor_id=instructor_id

STUDENT=User('STUDENT',student_id=3)
TEACHER=User('INSTRUCTOR',instructor_id=4)

class Phase18Contracts(unittest.TestCase):
    def test_positive_strict(self):
        for bad in (None,True,0,-1,'1.0','5 or 1=1',5.1,2**50):
            with self.subTest(bad=bad),self.assertRaises(ValidationError): svc.positive(bad)
        self.assertEqual(svc.positive('21'),21)

    def test_cross_offering_links_are_rejected(self):
        for link in ('https://example.org','//example.org','javascript:alert(1)',
                     '/offerings/12?tab=path','/offerings/999?tab=quizzes',
                     '/offerings/12?tab=materials&evil=1'):
            with self.subTest(link=link),self.assertRaises(ValidationError):svc._resource_path(link,12)
        self.assertEqual(svc._resource_path('/offerings/12?tab=materials',12),'/offerings/12?tab=materials')

    def test_student_cannot_edit_modules(self):
        with patch.object(svc,'fetch_one',return_value={'offering_id':12,'offering_status':'OPEN'}):
            with self.assertRaises(PermissionDeniedError):svc._offering_access(STUDENT,12,edit=True)

    def test_instructor_must_be_assigned(self):
        with patch.object(svc,'fetch_one',side_effect=[{'offering_id':12,'offering_status':'OPEN'},None]):
            with self.assertRaises(PermissionDeniedError):svc._offering_access(TEACHER,12,edit=True)

    def test_student_must_be_enrolled(self):
        with patch.object(svc,'fetch_one',side_effect=[{'offering_id':12,'offering_status':'OPEN'},None]):
            with self.assertRaises(PermissionDeniedError):svc._offering_access(STUDENT,12)

    def test_instructor_cannot_write_closed_offering(self):
        with patch.object(svc,'fetch_one',side_effect=[{'offering_id':12,'offering_status':'CLOSED'},{'ok':1}]):
            with self.assertRaises(BusinessRuleError):svc._offering_access(TEACHER,12,edit=True)

    def test_student_completion_rejects_non_boolean_and_non_student(self):
        for u,flag in [(STUDENT,'true'),(STUDENT,1),(TEACHER,True)]:
            with self.subTest(user=u.role,flag=flag),self.assertRaises(ValidationError):svc.set_completed(u,10,flag)

    def test_path_hides_locked_lesson_body_and_link(self):
        modules=[{'module_id':1,'prerequisite_module_id':None,'title':'A'},
                 {'module_id':2,'prerequisite_module_id':1,'title':'B'}]
        lessons=[{'lesson_id':4,'module_id':1,'title':'One','body':'Public','resource_path':None},
                 {'lesson_id':8,'module_id':2,'title':'Two','body':'Protected','resource_path':'/offerings/12?tab=quizzes'}]
        with patch.object(svc,'_offering_access',return_value=12),patch.object(svc,'fetch_all',side_effect=[modules,lessons,[]]):
            result=svc.path(STUDENT,12)
        self.assertFalse(result['modules'][0]['locked'])
        self.assertTrue(result['modules'][1]['locked'])
        self.assertEqual(result['modules'][1]['lessons'][0]['body'],'')
        self.assertEqual(result['modules'][1]['lessons'][0]['resource_path'],'')
        self.assertEqual(result['total_lessons'],2)

    def test_path_has_no_drafts_for_students(self):
        with patch.object(svc,'_offering_access',return_value=12),patch.object(svc,'fetch_all',return_value=[]) as mocked:
            result=svc.path(STUDENT,12)
        self.assertIn("STATUS='PUBLISHED'",mocked.call_args.args[0])
        self.assertEqual(result['modules'],[])

    def test_prerequisites_in_same_offering_and_earlier(self):
        with patch.object(svc,'fetch_one',return_value={'offering_id':99,'sort_order':10}):
            with self.assertRaises(ValidationError):svc._prerequisite(12,7,20)
        with patch.object(svc,'fetch_one',return_value={'offering_id':12,'sort_order':30}):
            with self.assertRaises(ValidationError):svc._prerequisite(12,7,20)

    def test_publishing_requires_real_lesson(self):
        module={'module_id':7,'offering_id':12,'status':'DRAFT','sort_order':10,'prerequisite_module_id':None}
        with patch.object(svc,'_module',return_value=module),patch.object(svc,'_offering_access',return_value=12), \
             patch.object(svc,'fetch_one',return_value={'n':0}),patch.object(svc,'execute') as execute:
            with self.assertRaises(BusinessRuleError):svc.update_module(TEACHER,7,{'status':'PUBLISHED'})
            execute.assert_not_called()

    def test_releases_have_atomic_private_deduplicated_notifications(self):
        module={'module_id':7,'offering_id':12,'status':'DRAFT','sort_order':10,'prerequisite_module_id':None}
        with patch.object(svc,'_module',return_value=module),patch.object(svc,'_offering_access',return_value=12), \
             patch.object(svc,'fetch_one',side_effect=[{'n':2},{'title':'Week one'}]), \
             patch.object(svc,'execute') as execute:
            svc.update_module(TEACHER,7,{'status':'PUBLISHED'})
        self.assertEqual(execute.call_count,2)
        sql=execute.call_args.args[0]
        self.assertIn('NOT EXISTS',sql)
        self.assertIn('STUDENT',sql)
        self.assertIn('u.USER_ID=s.USER_ID',sql)
        self.assertNotIn('STUDENT_MARK',sql)

    def test_scheduled_release_delays_notification(self):
        module={'module_id':7,'offering_id':12,'status':'DRAFT','sort_order':10,'prerequisite_module_id':None}
        with patch.object(svc,'_module',return_value=module),patch.object(svc,'_offering_access',return_value=12), \
             patch.object(svc,'fetch_one',side_effect=[{'n':2},None]),patch.object(svc,'execute') as execute:
            svc.update_module(TEACHER,7,{'status':'PUBLISHED','publish_at':'2099-01-01T12:30:00'})
        self.assertEqual(execute.call_count,1)

    def test_notification_scoped_by_user(self):
        with patch.object(svc,'execute',return_value=0),patch.object(svc,'fetch_one',return_value=None):
            with self.assertRaises(NotFoundError):svc.read_notification(STUDENT,77)
        with patch.object(svc,'fetch_all',return_value=[]),patch.object(svc,'fetch_one',return_value={'n':0}) as one:
            svc.notifications(STUDENT)
        self.assertIn('USER_ID=?',one.call_args.args[0])
        self.assertEqual(one.call_args.args[1],(17,))

    def test_weekly_goal_constraints(self):
        with patch.object(svc,'_offering_access',return_value=12),patch.object(svc,'execute') as execute:
            for invalid in (15,31,1801,'abc',True,-1):
                with self.subTest(invalid=invalid),self.assertRaises(ValidationError):svc.set_goal(STUDENT,12,invalid)
            svc.set_goal(STUDENT,12,150)
            self.assertEqual(execute.call_count,1)

    def test_copy_lesson_requires_same_offering_and_draft(self):
        src={'lesson_id':8,'offering_id':12}
        with patch.object(svc,'fetch_one',side_effect=[src,{'module_id':9,'offering_id':99,'status':'DRAFT'}]), \
             patch.object(svc,'_offering_access',return_value=12),patch.object(svc,'execute') as writer:
            with self.assertRaises(PermissionDeniedError):svc.copy_lesson(TEACHER,8,9)
            writer.assert_not_called()
        with patch.object(svc,'fetch_one',side_effect=[src,{'module_id':9,'offering_id':12,'status':'PUBLISHED'}]), \
             patch.object(svc,'_offering_access',return_value=12),patch.object(svc,'execute') as writer:
            with self.assertRaises(BusinessRuleError):svc.copy_lesson(TEACHER,8,9)
            writer.assert_not_called()

    def test_copy_lesson_requires_instructor(self):
        with patch.object(svc,'fetch_one',return_value={'lesson_id':8,'offering_id':12}), \
             patch.object(svc,'_offering_access',side_effect=PermissionDeniedError('students cannot copy')):
            with self.assertRaises(PermissionDeniedError):svc.copy_lesson(STUDENT,8,9)

    def test_copy_lesson_inserts_same_course_and_author(self):
        with patch.object(svc,'fetch_one',side_effect=[{'lesson_id':8,'offering_id':12},
             {'module_id':9,'offering_id':12,'status':'DRAFT'}, {'n':3,'last_order':30}]), \
             patch.object(svc,'_offering_access',return_value=12), patch.object(svc,'execute',return_value=1) as writer:
            result=svc.copy_lesson(TEACHER,8,9)
        self.assertTrue(result['copied']);self.assertIn('INSERT INTO',writer.call_args.args[0])
        self.assertIn('SELECT ?,TITLE,BODY,RESOURCE_PATH',writer.call_args.args[0])
        self.assertEqual(writer.call_args.args[1],(9,40,17,8))

    def test_mark_all_notification_is_private(self):
        with patch.object(svc,'execute',return_value=4) as writer:
            self.assertEqual(svc.read_all_notifications(TEACHER)['updated'],4)
        self.assertIn('WHERE USER_ID=?',writer.call_args.args[0])
        self.assertEqual(writer.call_args.args[1],(17,))

    def test_clone_module_copies_lessons_to_new_draft_in_same_offering(self):
        source={'module_id':7,'offering_id':12,'status':'PUBLISHED'}
        detail={'module_id':7,'offering_id':12,'title':'Week 1', 'description':'Basics',
                'outcome_label':'Understand topics','prerequisite_module_id':None}
        queries=[{'offering_id':12},detail,{'n':3,'last_order':30},{'module_id':45},{'n':2}]
        with patch.object(svc,'_module',return_value=source),patch.object(svc,'_offering_access',return_value=12),\
             patch.object(svc,'fetch_one',side_effect=queries),patch.object(svc,'execute',return_value=1) as writer:
            result=svc.clone_module(TEACHER,7)
        self.assertEqual(result,{'module_id':45,'status':'DRAFT','copied_lessons':2})
        self.assertEqual(writer.call_count,2)
        module_sql,module_args=writer.call_args_list[0].args
        lesson_sql,lesson_args=writer.call_args_list[1].args
        self.assertIn("'DRAFT',NULL",module_sql)
        self.assertEqual(module_args,(12,'Week 1 (Copy)','Basics','Understand topics',40,None,17))
        self.assertIn('SELECT ?,TITLE,BODY,RESOURCE_PATH',lesson_sql)
        self.assertEqual(lesson_args,(45,17,7))

    def test_clone_module_rejects_unassigned_instructor(self):
        with patch.object(svc,'_module',return_value={'module_id':7,'offering_id':12}),\
             patch.object(svc,'_offering_access',side_effect=PermissionDeniedError('not assigned')),\
             patch.object(svc,'execute') as writer:
            with self.assertRaises(PermissionDeniedError):svc.clone_module(TEACHER,7)
            writer.assert_not_called()

    def test_clone_module_respects_100_module_cap(self):
        info={'module_id':7,'offering_id':12,'title':'A','description':None,
              'outcome_label':None,'prerequisite_module_id':None}
        with patch.object(svc,'_module',return_value=info),patch.object(svc,'_offering_access',return_value=12),\
             patch.object(svc,'fetch_one',side_effect=[{'offering_id':12},info,{'n':100,'last_order':1000}]),\
             patch.object(svc,'execute') as writer:
            with self.assertRaises(BusinessRuleError):svc.clone_module(TEACHER,7)
            writer.assert_not_called()

    def test_clone_module_never_crosses_offerings(self):
        info={'module_id':7,'offering_id':99,'title':'A'}
        with patch.object(svc,'_module',return_value={'module_id':7,'offering_id':12}),\
             patch.object(svc,'_offering_access',return_value=12),\
             patch.object(svc,'fetch_one',side_effect=[{'offering_id':12},info]),\
             patch.object(svc,'execute') as writer:
            with self.assertRaises(NotFoundError):svc.clone_module(TEACHER,7)
            writer.assert_not_called()

    def test_reorder_rejects_duplicates_invalid_ids_and_non_lists(self):
        with patch.object(svc,'_module',return_value={'module_id':7,'offering_id':12}),\
             patch.object(svc,'_offering_access',return_value=12),patch.object(svc,'execute') as writer:
            for bad in (None,'1,2',[1,1],[0,3],[3,'not-an-id'],list(range(1,52))):
                with self.subTest(bad=bad),self.assertRaises(ValidationError):svc.reorder_lessons(TEACHER,7,bad)
            writer.assert_not_called()

    def test_reorder_preserves_existing_lesson_set(self):
        rows=[{'lesson_id':1,'sort_order':10},{'lesson_id':2,'sort_order':20}]
        with patch.object(svc,'_module',return_value={'module_id':7,'offering_id':12}),\
             patch.object(svc,'_offering_access',return_value=12),\
             patch.object(svc,'fetch_one',return_value={'module_id':7,'offering_id':12,'status':'DRAFT'}),\
             patch.object(svc,'fetch_all',return_value=rows),patch.object(svc,'execute') as writer:
            for wrong in ([2],[2,3]):
                with self.subTest(wrong=wrong),self.assertRaises(ValidationError):svc.reorder_lessons(TEACHER,7,wrong)
            writer.assert_not_called()

    def test_reorder_disallows_published_lessons(self):
        with patch.object(svc,'_module',return_value={'module_id':7,'offering_id':12}),\
             patch.object(svc,'_offering_access',return_value=12),\
             patch.object(svc,'fetch_one',return_value={'module_id':7,'offering_id':12,'status':'PUBLISHED'}),\
             patch.object(svc,'execute') as writer:
            with self.assertRaises(BusinessRuleError):svc.reorder_lessons(TEACHER,7,[2,1])
            writer.assert_not_called()

    def test_reorder_two_phase_reassigns_unique_positive_slots(self):
        rows=[{'lesson_id':1,'sort_order':10},{'lesson_id':2,'sort_order':20},
              {'lesson_id':3,'sort_order':30}]
        with patch.object(svc,'_module',return_value={'module_id':7,'offering_id':12}),\
             patch.object(svc,'_offering_access',return_value=12),\
             patch.object(svc,'fetch_one',return_value={'module_id':7,'offering_id':12,'status':'DRAFT'}),\
             patch.object(svc,'fetch_all',return_value=rows),patch.object(svc,'execute') as writer:
            result=svc.reorder_lessons(TEACHER,7,[3,1,2])
        self.assertTrue(result['reordered'])
        self.assertEqual(writer.call_count,6)
        self.assertEqual([c.args[1] for c in writer.call_args_list],[(40,3,7),(50,1,7),(60,2,7),
                                                                    (10,3,7),(20,1,7),(30,2,7)])

    def test_reorder_unchanged_skips_writes(self):
        with patch.object(svc,'_module',return_value={'module_id':7,'offering_id':12}),\
             patch.object(svc,'_offering_access',return_value=12),\
             patch.object(svc,'fetch_one',return_value={'module_id':7,'offering_id':12,'status':'DRAFT'}),\
             patch.object(svc,'fetch_all',return_value=[{'lesson_id':3,'sort_order':10}]),\
             patch.object(svc,'execute') as writer:
            self.assertFalse(svc.reorder_lessons(TEACHER,7,[3])['reordered'])
            writer.assert_not_called()

    def test_notifications_are_cursor_paginated_and_user_private(self):
        rows=[{'notification_id':i} for i in range(90,58,-1)]
        with patch.object(svc,'fetch_all',return_value=rows) as all_rows,\
             patch.object(svc,'fetch_one',return_value={'n':11}):
            result=svc.notifications(STUDENT,unread_only=True,before_id=101,limit=30)
        self.assertTrue(result['has_more'])
        self.assertEqual(result['next_cursor'],61)
        self.assertEqual(len(result['items']),30)
        self.assertEqual(result['unread'],11)
        sql,params=all_rows.call_args.args
        self.assertIn('USER_ID=?',sql)
        self.assertIn("IS_READ='N'",sql)
        self.assertIn('NOTIFICATION_ID < ?',sql)
        self.assertEqual(params,(17,101))

    def test_notifications_reject_unbounded_pages_and_bad_cursor(self):
        for kwargs in ({'limit':51},{'limit':0},{'before_id':'2 OR 1=1'},
                       {'unread_only':'yes'},{'before_id':True}):
            with self.subTest(kwargs=kwargs),self.assertRaises(ValidationError):
                svc.notifications(STUDENT,**kwargs)

    def test_official_grading_state_is_not_modified(self):
        code=(BACKEND/'learning'/'services.py').read_text()
        for secret in ('UPDATE STUDENT_MARK','UPDATE COURSE_GRADE','QUIZ_ANSWER_KEY','UPDATE QUIZ_ATTEMPT'):
            self.assertNotIn(secret,code.upper())

class Phase23BulkLessonContracts(unittest.TestCase):
    def _call(self, payload, existing=None, status='DRAFT', count=0, last=0):
        module={'module_id':6,'offering_id':12,'status':status}
        with patch.object(svc,'_module',return_value=module), \
             patch.object(svc,'_offering_access',return_value=12), \
             patch.object(svc,'fetch_one',side_effect=[module,{'n':count,'last_order':last}]), \
             patch.object(svc,'fetch_all',return_value=existing or []), \
             patch.object(svc,'execute',return_value=1) as inserts:
            result=svc.bulk_create_lessons(TEACHER,6,payload)
        return result, inserts.call_args_list

    def test_preview_has_no_database_writes(self):
        result,calls=self._call({'dry_run':True,'lessons':[{'title':'Chapter 1'},{'title':'Chapter 2'}]})
        self.assertEqual(result['created'],0)
        self.assertEqual(result['valid_count'],2)
        self.assertEqual(calls,[])

    def test_commit_is_atomic_and_orders_lesson_rows(self):
        result,calls=self._call({'lessons':[{'title':'One'},{'title':'Two'}]},count=2,last=20)
        self.assertEqual(result['created'],2)
        self.assertEqual([x.args[1][4] for x in calls],[30,40])
        self.assertEqual([x.args[1][0] for x in calls],[6,6])

    def test_duplicate_untrusted_and_cross_course_links_are_rejected(self):
        bad=[{'lessons':[{'title':'One'},{'title':'one'}]},
             {'lessons':[{'title':'Only', 'resource_path':'https://bad.example'}]},
             {'lessons':[{'title':'Only', 'resource_path':'/offerings/99?tab=materials'}]},
             {'dry_run':'yes','lessons':[{'title':'Only'}]},
             {'lessons':[{'title':' '}]},
             {'lessons':[{'title':'Only'}]*31}]
        for payload in bad:
            with self.subTest(payload=payload),self.assertRaises(ValidationError):
                self._call(payload)

    def test_existing_titles_and_published_modules_cannot_be_bulk_edited(self):
        with self.assertRaises(BusinessRuleError):
            self._call({'lessons':[{'title':'Same'}]},existing=[{'title':' SAME '}])
        with self.assertRaises(BusinessRuleError):
            self._call({'lessons':[{'title':'New'}]},status='PUBLISHED')
        with self.assertRaises(BusinessRuleError):
            self._call({'lessons':[{'title':'New'},{'title':'Another'}]},count=49)

    def test_not_assigned_instructor_is_denied_before_writes(self):
        with patch.object(svc,'_module',return_value={'module_id':6,'offering_id':12}), \
             patch.object(svc,'_offering_access',side_effect=PermissionDeniedError('not assigned')), \
             patch.object(svc,'execute') as writer:
            with self.assertRaises(PermissionDeniedError):
                svc.bulk_create_lessons(TEACHER,6,{'lessons':[{'title':'Hello'}]})
            writer.assert_not_called()

class Phase23AnalyticsContracts(unittest.TestCase):
    def _report(self, enrolled):
        modules=[{'module_id':1,'title':'Week 1','status':'PUBLISHED','outcome_label':'Foundations',
                  'total_lessons':2,'completed_learner_lessons':7},
                 {'module_id':2,'title':'Week 2','status':'PUBLISHED','outcome_label':None,
                  'total_lessons':3,'completed_learner_lessons':5},
                 {'module_id':3,'title':'Draft','status':'DRAFT','outcome_label':'Later',
                  'total_lessons':1,'completed_learner_lessons':1}]
        with patch.object(svc,'_offering_access',return_value=12), \
             patch.object(svc,'fetch_one',return_value={'n':enrolled}), \
             patch.object(svc,'fetch_all',return_value=modules) as query:
            report=svc.progress_report(TEACHER,12)
        self.assertIn('STUDENT_ID IN',query.call_args.args[0])
        self.assertEqual(query.call_args.args[1],(12,12))
        return report

    def test_small_cohorts_do_not_expose_completion_counts(self):
        result=self._report(3)
        self.assertTrue(result['privacy_suppressed'])
        self.assertIsNone(result['overall_completion_rate'])
        self.assertTrue(all(m['completed_learner_lessons'] is None for m in result['modules']))
        self.assertTrue(all(m['completion_rate'] is None for m in result['modules']))
        self.assertEqual(result['enrolled_students'],3)

    def test_coverage_and_published_completion_are_aggregated(self):
        result=self._report(6)
        self.assertFalse(result['privacy_suppressed'])
        self.assertEqual(result['published_modules'],2)
        self.assertEqual(result['published_outcomes'],1)
        self.assertEqual(result['missing_outcomes'],1)
        self.assertEqual(result['overall_completion_rate'],40.0)
        self.assertEqual(result['modules'][0]['completion_rate'],58.3)

    def test_student_cannot_query_staff_analytics(self):
        with patch.object(svc,'_offering_access') as allowed:
            with self.assertRaises(PermissionDeniedError): svc.progress_report(STUDENT,12)
            allowed.assert_not_called()

if __name__=='__main__':unittest.main()
