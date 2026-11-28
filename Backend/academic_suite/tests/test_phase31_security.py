"""Mocked security boundary tests: not a replacement for live Oracle integration."""
import contextlib
import importlib
import pathlib
import sys
import types
import unittest
from unittest.mock import patch, Mock

ROOT=pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))


class ServiceSecurityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old={name:sys.modules.get(name) for name in
                 ('database','database.query','database.connection','database.schema',
                  'learning','learning.services','quiz','quiz.repository','academic_suite.services')}
        db=types.ModuleType('database'); db.__path__=[]
        query=types.ModuleType('database.query')
        query.fetch_one=Mock(return_value=None)
        query.fetch_all=Mock(return_value=[])
        query.execute=Mock(return_value=1)
        query.execute_procedure=Mock(return_value=None)
        connection=types.ModuleType('database.connection')
        connection.oracle_transaction=contextlib.nullcontext
        schema=types.ModuleType('database.schema')
        schema.object_name=lambda name:'EDUSPHERE_OWNER.'+name
        learning=types.ModuleType('learning');learning.__path__=[]
        learning_services=types.ModuleType('learning.services')
        learning_services._offering_access=lambda user,oid,edit=False: int(oid)
        learning_services.copy_learning_path=Mock(return_value={'module_count':2,'lesson_count':3})
        quiz=types.ModuleType('quiz');quiz.__path__=[]
        quiz_repo=types.ModuleType('quiz.repository')
        quiz_repo.get_question=lambda qid:{'question_id':qid}
        quiz_repo.question_access_for_instructor=lambda *a,**k:True
        cls.modules={'database':db,'database.query':query,'database.connection':connection,
               'database.schema':schema,'learning':learning,'learning.services':learning_services,
               'quiz':quiz,'quiz.repository':quiz_repo}
        sys.modules.update(cls.modules)
        cls.svc=importlib.import_module('academic_suite.services')
        cls.query=query
        from core.exceptions import PermissionDeniedError, BusinessRuleError, NotFoundError
        cls.Denied=PermissionDeniedError;cls.Rule=BusinessRuleError;cls.NotFound=NotFoundError
    @classmethod
    def tearDownClass(cls):
        for name,old in cls.old.items():
            if old is None:sys.modules.pop(name,None)
            else:sys.modules[name]=old

    def setUp(self):
        self.student=types.SimpleNamespace(role='STUDENT',user_id=30,student_id=8,instructor_id=None)
        self.teacher=types.SimpleNamespace(role='INSTRUCTOR',user_id=11,student_id=None,instructor_id=3)
        self.admin=types.SimpleNamespace(role='ADMIN',user_id=20,student_id=None,instructor_id=None)
        self.query.fetch_one.reset_mock(return_value=True,side_effect=True)
        self.query.fetch_all.reset_mock(return_value=True,side_effect=True)
        self.query.execute.reset_mock(return_value=True,side_effect=True)
        self.query.execute_procedure.reset_mock(return_value=True,side_effect=True)

    def test_student_cannot_enumerate_private_drafts(self):
        with self.assertRaises(self.Denied):self.svc.list_drafts(self.student,12)
        self.query.fetch_all.assert_not_called()
    def test_student_cannot_view_gradebook(self):
        with self.assertRaises(self.Denied):self.svc.gradebook(self.student,12)
        self.query.fetch_all.assert_not_called()
    def test_student_cannot_request_grade_correction(self):
        with self.assertRaises(self.Denied):self.svc.request_amendment(self.student,1,99,'A valid 20 character reason')
        self.query.fetch_one.assert_not_called()
    def test_instructor_cannot_approve_mark_changes(self):
        with self.assertRaises(self.Denied):self.svc.decide_amendment(self.teacher,42,'APPROVED','A detailed decision note')
        self.query.execute.assert_not_called()
    def test_student_cannot_view_admin_queue(self):
        with self.assertRaises(self.Denied):self.svc.amendment_queue(self.student)
        self.query.fetch_all.assert_not_called()
    def test_instructor_cannot_use_student_recovery_endpoint(self):
        with self.assertRaises(self.Denied):self.svc.recovery_receipt(self.teacher,12)
        self.query.fetch_one.assert_not_called()
    def test_student_cannot_recover_foreign_attempt(self):
        self.query.fetch_one.return_value=None
        with self.assertRaises(self.NotFound):self.svc.recovery_receipt(self.student,14)
        self.query.execute.assert_not_called()
    def test_recovery_receipt_is_no_secret_projection(self):
        self.query.fetch_one.side_effect=[{'quiz_id':9,'submitted_at':None,'submission_state':'READY'}, {'n':3}]
        result=self.svc.recovery_receipt(self.student,21)
        self.assertEqual(result['saved_response_count'],3)
        self.assertEqual(result['status'],'IN_PROGRESS')
        self.assertFalse(result['answers_included'])
        self.assertNotIn('correct_answer',result)
        self.assertEqual(self.query.fetch_one.call_args_list[0].args[1],(21,8))
    def test_assignment_receipts_always_scope_owner(self):
        self.query.fetch_all.return_value=[{'submission_id':42,'submission_version':3,'submission_status':'SUBMITTED'}]
        result=self.svc.assignment_receipt(self.student,7)
        self.assertEqual(len(result['submissions']),1)
        self.assertEqual(self.query.fetch_all.call_args.args[1],(7,8))
    def test_recovery_catalog_requires_student_role(self):
        with self.assertRaises(self.Denied):
            self.svc.recovery_options(self.teacher)
        self.query.fetch_all.assert_not_called()

    def test_recovery_catalog_is_scoped_and_has_only_safe_metadata(self):
        self.query.fetch_all.side_effect=[
            [{'assignment_id':7,'assignment_title':'Homework', 'course_code':'CS101',
              'course_name':'Algorithms','offering_id':3,'due_date':None,
              'answer_key':'NOT FOR CLIENT','marks_obtained':88}],
            [{'attempt_id':8,'attempt_no':1,'quiz_id':9,'quiz_title':'Midterm',
              'offering_id':3,'course_code':'CS101','course_name':'Algorithms',
              'submitted_at':None,'hidden_tests':'SECRET','final_marks':70}]]
        result=self.svc.recovery_options(self.student)
        self.assertEqual(len(result['assignments']),1)
        self.assertEqual(len(result['quizzes']),1)
        self.assertNotIn('answer_key',str(result))
        self.assertNotIn('hidden_tests',str(result))
        self.assertNotIn('final_marks',str(result))
        self.assertIn('e.STUDENT_ID=?',self.query.fetch_all.call_args_list[0].args[0])
        self.assertIn("ENROLLMENT_STATUS='ENROLLED'",self.query.fetch_all.call_args_list[0].args[0])
        self.assertIn('qa.STUDENT_ID=?',self.query.fetch_all.call_args_list[1].args[0])
        self.assertEqual(self.query.fetch_all.call_args_list[0].args[1],(8,))
        self.assertEqual(self.query.fetch_all.call_args_list[1].args[1],(8,))

    def test_recovery_catalog_rejects_unbounded_lists(self):
        self.query.fetch_all.side_effect=[[{'assignment_id':i} for i in range(201)],[]]
        with self.assertRaises(self.Rule):
            self.svc.recovery_options(self.student)

    def test_assignment_receipt_unknown_or_foreign_activity_is_not_found(self):
        self.query.fetch_one.return_value=None
        with self.assertRaises(self.NotFound):
            self.svc.assignment_receipt(self.student,123)
        self.query.fetch_all.assert_not_called()
        self.assertEqual(self.query.fetch_one.call_args.args[1],(123,8,8))

    def test_approved_mark_request_self_review_is_blocked(self):
        self.query.fetch_one.return_value={'request_id':6,'status':'PENDING','requested_by_user_id':20}
        with self.assertRaises(self.Denied):self.svc.decide_amendment(self.admin,6,'APPROVED','Authoritative staff review note')
        self.query.execute.assert_not_called()
    def test_finalized_mark_request_cannot_be_reopened(self):
        self.query.fetch_one.return_value={'request_id':6,'status':'APPROVED','requested_by_user_id':11}
        with self.assertRaises(self.Rule):self.svc.decide_amendment(self.admin,6,'REJECTED','Authoritative staff review note')
        self.query.execute.assert_not_called()
    def test_instructor_cannot_copy_course_to_same_offering(self):
        with self.assertRaises(Exception):self.svc.course_reuse(self.teacher,5,5,True)
        self.query.execute.assert_not_called()
    def test_gradebook_has_no_write_side_effect(self):
        self.query.fetch_all.side_effect=[[],[],[]]
        self.svc.gradebook(self.teacher,3)
        self.query.execute.assert_not_called()
    def test_single_enrollment_gradebook_scopes_mark_query(self):
        self.query.fetch_all.side_effect=[[],[{'enrollment_id':77,'student_id':8}],[]]
        result=self.svc.gradebook(self.teacher,3,enrollment_id=77)
        self.assertEqual(result['students'][0]['enrollment_id'],77)
        mark_query=self.query.fetch_all.call_args
        self.assertIn('e.ENROLLMENT_ID=?',mark_query.args[0])
        self.assertEqual(mark_query.args[1],(3,77))
        self.query.execute.assert_not_called()
    def test_gradebook_component_metadata_only_in_staff_view(self):
        self.query.fetch_all.side_effect=[
            [{'component_id':4,'component_name':'Essay','component_type':'ASSIGNMENT','weight_percentage':100,'max_marks':20}],
            [{'enrollment_id':77,'student_id':8}],
            [{'mark_id':200,'enrollment_id':77,'component_id':4,'marks_obtained':15}]]
        rows=self.svc.gradebook(self.teacher,3,enrollment_id=77)['students']
        self.assertEqual(rows[0]['components'][0]['mark_id'],200)
        self.assertEqual(rows[0]['components'][0]['component_name'],'Essay')
        self.assertEqual(rows[0]['components'][0]['component_type'],'ASSIGNMENT')
        self.query.execute.assert_not_called()
    def test_gradebook_cross_component_fails_closed(self):
        self.query.fetch_all.side_effect=[[],[{'enrollment_id':77,'student_id':8}],
            [{'mark_id':200,'enrollment_id':77,'component_id':4,'marks_obtained':15}]]
        with self.assertRaises(self.Rule):self.svc.gradebook(self.teacher,3)
        self.query.execute.assert_not_called()

    def test_gradebook_duplicate_marks_fail_closed(self):
        m={'mark_id':200,'enrollment_id':77,'component_id':4,'marks_obtained':15}
        self.query.fetch_all.side_effect=[
            [{'component_id':4,'component_name':'Essay','component_type':'ASSIGNMENT','weight_percentage':100,'max_marks':20}],
            [{'enrollment_id':77,'student_id':8}],[m,dict(m,mark_id=201)]]
        with self.assertRaises(self.Rule):self.svc.gradebook(self.teacher,3)
        self.query.execute.assert_not_called()

    def test_draft_uses_authorized_question_scope(self):
        from quiz import repository as repo
        payload={'title':'Weekly quiz','sections':[{'name':'Set A','question_ids':[1,2],
                 'draw_count':1,'marks_each':'1.00'}]}
        with patch.object(repo,'question_access_for_instructor',return_value=False):
            with self.assertRaises(self.Denied):self.svc.save_draft(self.teacher,4,payload)
        self.query.execute.assert_not_called()

if __name__=='__main__':unittest.main()
