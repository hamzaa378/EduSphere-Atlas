"""Grade revision, authorization and simulated writer interleavings."""
from datetime import datetime
from decimal import Decimal, InvalidOperation
import sys
import types
import unittest
from unittest.mock import Mock, patch
from core.exceptions import GradingConflictError, ValidationError, BusinessRuleError, PermissionDeniedError, NotFoundError
from core.constants import Roles
from quiz.grading_revision import grading_revision, require_grading_revision, validate_release_snapshot
from test_preview7a_quiz import load

class RevisionTests(unittest.TestCase):
    def setUp(self):
        self.header={'grading_id':5,'quiz_id':4,'attempt_id':11,'student_id':3,'component_id':None,'grading_status':'REVIEWED','max_marks':Decimal('10.00'),'final_marks':Decimal('4.00'),'reviewed_at':datetime(2026,12,1),'instructor_notes':'Original'}
        self.grades=[{'question_id':1,'marks_awarded':Decimal('4.00'),'max_marks':Decimal('5.00'),'question_type':'CODING','grading_note':'Original','response_text':'code'},{'question_id':2,'marks_awarded':Decimal('0.00'),'max_marks':Decimal('5.00'),'question_type':'MCQ_SINGLE','grading_note':None}]
        self.version=grading_revision(self.header,self.grades)
    def test_deterministic_order(self):
        self.assertEqual(self.version,grading_revision(dict(reversed(list(self.header.items()))),list(reversed(self.grades))))
    def test_header_changes(self):
        for key,val in [('grading_status','RELEASED'),('final_marks',Decimal('5')),('instructor_notes','New'),('reviewed_at',datetime(2026,12,2)),('attempt_id',12)]:
            with self.subTest(key=key): self.assertNotEqual(self.version,grading_revision(dict(self.header,**{key:val}),self.grades))
    def test_question_changes_even_when_total_same(self):
        rows=[dict(self.grades[0],marks_awarded=Decimal('3')),dict(self.grades[1],marks_awarded=Decimal('1'))]
        self.assertNotEqual(self.version,grading_revision(self.header,rows))
        self.assertNotEqual(self.version,grading_revision(self.header,[dict(self.grades[0],grading_note='Other'),self.grades[1]]))
    def test_required_token(self):
        for bad in [None,True,0,{},'', 'A'*64,'0'*63,'0'*65,'0'*64]:
            with self.subTest(bad=bad),self.assertRaises(GradingConflictError):require_grading_revision(bad,self.header,self.grades)
        require_grading_revision(self.version,self.header,self.grades)

class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.header={'grading_id':5,'quiz_id':4,'attempt_id':11,'student_id':3,'component_id':None,'grading_status':'REVIEWED','max_marks':Decimal('10.00'),'final_marks':Decimal('4.00'),'instructor_notes':'Original'}
        self.grades=[{'question_id':1,'marks_awarded':Decimal('4.00'),'max_marks':Decimal('5.00'),'question_type':'CODING','grading_note':'Original'}]
        self.version=grading_revision(self.header,self.grades)
        self.events=[]
        self.lock=Mock(side_effect=lambda *_:self.events.append('lock'))
        self.fake=types.ModuleType('quiz.auto_grader');self.fake.lock_quiz_enrollment=self.lock
        self.env=dict(__package__='quiz',Roles=Roles,require_role=lambda *_:None,Decimal=Decimal,InvalidOperation=InvalidOperation,ValidationError=ValidationError,BusinessRuleError=BusinessRuleError,PermissionDeniedError=PermissionDeniedError,NotFoundError=NotFoundError,grading_revision=grading_revision,require_grading_revision=require_grading_revision,validate_release_snapshot=validate_release_snapshot,get_grading_for_attempt=Mock(return_value=self.header),get_quiz_context=Mock(return_value={'offering_id':7}),instructor_owns_offering=Mock(return_value=True),get_enrollment_context_for_quiz_attempt=Mock(return_value={'enrollment_id':20}),get_question_grades=Mock(side_effect=lambda *_:self.events.append('rows') or self.grades),set_question_grade=Mock(return_value=1),update_grading_review=Mock(return_value=1),synchronize_quiz_component_mark=Mock(),log_activity=Mock(),release_grading=Mock(return_value=1))
    def invoke(self, name, *args, **kwargs):
        previous=self.env.get(name);fn=load(name,self.env)
        if previous is not None:self.env[name]=previous
        with patch.dict(sys.modules,{'quiz.auto_grader':self.fake}):return fn(*args,**kwargs)
    def review(self,revision,**kw):return self.invoke('review_grading',2,3,Roles.INSTRUCTOR,11,expected_revision=revision,**kw)
    def release(self,revision):return self.invoke('release_grading',2,3,Roles.INSTRUCTOR,11,expected_revision=revision)
    def detail(self):return self.invoke('instructor_grading_detail',Roles.INSTRUCTOR,3,11)
    def no_writes(self):
        for key in ['set_question_grade','update_grading_review','synchronize_quiz_component_mark','release_grading']:self.env[key].assert_not_called()
    def test_detail_reads_under_lock(self):
        self.assertEqual(self.detail()['grading_revision'],self.version);self.assertEqual(self.events,['lock','rows'])
        self.assertEqual(self.env['instructor_owns_offering'].call_count,2)
    def test_detail_checks_authorization_before_lock(self):
        self.env['instructor_owns_offering'].return_value=False
        with self.assertRaises(PermissionDeniedError):self.detail()
        self.lock.assert_not_called()
    def test_detail_checks_authorization_after_lock(self):
        self.env['instructor_owns_offering'].side_effect=[True,False]
        with self.assertRaises(PermissionDeniedError):self.detail()
        self.env['get_question_grades'].assert_not_called()
    def test_review_stale_header_after_lock(self):
        self.lock.side_effect=lambda *_:self.header.update(instructor_notes='Other instructor')
        with self.assertRaises(GradingConflictError):self.review(self.version)
        self.no_writes()
    def test_review_stale_question_after_lock(self):
        self.lock.side_effect=lambda *_:self.grades[0].update(grading_note='Updated')
        with self.assertRaises(GradingConflictError):self.review(self.version)
        self.no_writes()
    def test_review_missing_version(self):
        with self.assertRaises(GradingConflictError):self.review(None)
        self.no_writes()
    def test_review_current(self):
        result=self.review(self.version,notes='Updated');self.assertEqual(result['final_marks'],4)
        self.env['update_grading_review'].assert_called_once()
    def test_review_preserves_automatic_verdict_evidence(self):
        from quiz.verdict_summary import attach_verdict_counts,read_verdict_counts
        self.grades[0]['grading_note']=attach_verdict_counts('Automatic.',['pass','wrong_output'])
        revision=grading_revision(self.header,self.grades)
        self.review(revision,question_reviews=[{'question_id':1,'marks_awarded':5,'feedback':'Instructor override.'}])
        note=self.env['set_question_grade'].call_args.args[-1]
        self.assertTrue(note.startswith('Instructor override.'))
        self.assertEqual(read_verdict_counts(note)['wrong_output'],1)
    def test_notes_bounded_before_write(self):
        for notes in [True,{},'é'*501]:
            with self.assertRaises(ValidationError):self.review(self.version,notes=notes)
        self.no_writes()
    def test_release_stale_grade(self):
        self.lock.side_effect=lambda *_:self.header.update(final_marks=Decimal('5'))
        with self.assertRaises(GradingConflictError):self.release(self.version)
        self.no_writes()
    def test_release_stale_status(self):
        self.lock.side_effect=lambda *_:self.header.update(grading_status='RELEASED')
        with self.assertRaises(GradingConflictError):self.release(self.version)
        self.no_writes()
    def test_release_current(self):
        self.release(self.version);self.env['release_grading'].assert_called_once_with(5)
    def test_release_missing_version(self):
        with self.assertRaises(GradingConflictError):self.release(None)
        self.no_writes()
    def test_release_rejects_wrong_status_even_current(self):
        self.header['grading_status']='AUTO_GRADED'
        with self.assertRaises(BusinessRuleError):self.release(grading_revision(self.header,self.grades))
        self.no_writes()

    def test_release_rejects_invalid_final_marks(self):
        for mark in [None, 'NaN', 'Infinity', -1, 11, True]:
            with self.subTest(mark=mark):
                self.header['final_marks']=mark
                with self.assertRaises(BusinessRuleError):self.release(grading_revision(self.header,self.grades))
        self.no_writes()
    def test_release_rejects_invalid_question_marks(self):
        for mark in [None,'NaN',-1,6]:
            with self.subTest(mark=mark):
                self.grades[0]['marks_awarded']=mark
                with self.assertRaises(BusinessRuleError):self.release(grading_revision(self.header,self.grades))
        self.no_writes()
    def test_release_requires_question_rows(self):
        self.grades.clear()
        with self.assertRaises(BusinessRuleError):self.release(grading_revision(self.header,self.grades))
        self.no_writes()
    def test_release_rejects_duplicate_question_grades(self):
        self.grades.append(dict(self.grades[0]))
        with self.assertRaises(BusinessRuleError):self.release(grading_revision(self.header,self.grades))
        self.no_writes()
    def test_official_total_must_reconcile(self):
        self.header.update(component_id=8,final_marks=3)
        with self.assertRaises(BusinessRuleError):self.release(grading_revision(self.header,self.grades))
        self.no_writes()
        self.header['final_marks']=4
        self.release(grading_revision(self.header,self.grades))
        self.env['release_grading'].assert_called_once()
    def test_practice_adjustment_may_differ_from_question_sum(self):
        self.header['final_marks']=3
        self.release(grading_revision(self.header,self.grades))
        self.env['release_grading'].assert_called_once()
