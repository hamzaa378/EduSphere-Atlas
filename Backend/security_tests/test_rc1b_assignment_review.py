"""Assignment review revision and atomicity contract. No native Oracle writes."""
import contextlib
import copy
import csv
import io
import json
import os
import sys
import types
import unittest
from decimal import Decimal
from unittest.mock import patch, Mock

try:
    import pyodbc
except ImportError:
    pyodbc = types.ModuleType('pyodbc')
    pyodbc.Error = type('DriverError', (Exception,), {})
    pyodbc.connect = Mock(side_effect=AssertionError('Unexpected native database access'))
    sys.modules['pyodbc'] = pyodbc
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'edusphere.settings')
os.environ['DJANGO_SECRET_KEY'] = 'rc1b-portable-test-key-not-for-deployment'
os.environ['JWT_SECRET'] = 'rc1b-portable-test-signing-key-not-for-deployment'
import django
django.setup()
from assignments import services, workflows, repository
from assignments.review_revision import review_revision, review_projection, require_review_revisions
from assignments.rubrics import normalize_rubric
from core.exceptions import GradingConflictError, ValidationError, NotFoundError, PermissionDeniedError


def fixture(sid=1):
    return dict(assignment_id=28, submission_id=sid, student_id=sid+10,
                submission_version=1, submission_status='SUBMITTED', feedback='Original',
                practice_marks=Decimal('0.00'), rubric_total=None, rubric_scores=None,
                auto_marks=None, judge_status=None, component_id=None,
                practice_max_marks=Decimal('10.00'), official_max_marks=None, review_rubric=None)


class FingerprintTests(unittest.TestCase):
    def test_deterministic_raw_snapshot_and_order(self):
        row=fixture(); self.assertEqual(review_revision(row), review_revision(dict(reversed(list(row.items())))))
        self.assertEqual(review_revision(row), review_revision({**row,'submission_preview':'Not part of grading'}))

    def test_all_grading_context_changes_invalidate(self):
        row=fixture(); rev=review_revision(row)
        for key,value in dict(submission_id=2,assignment_id=29,student_id=20,submission_version=2,
                              feedback='Changed',practice_marks=None, rubric_total=3,rubric_scores='{"x":3}',
                              auto_marks=7,judge_status='GRADED',submission_status='DRAFT',component_id=5,
                              practice_max_marks=11,official_max_marks=10,review_rubric='{}').items():
            with self.subTest(key=key): self.assertNotEqual(rev,review_revision({**row,key:value}))

    def test_zero_not_missing(self):
        self.assertNotEqual(review_revision(fixture()),review_revision({**fixture(),'practice_marks':None}))

    def test_projection_removes_internal_rubric(self):
        row={**fixture(),'review_rubric':'internal'}
        output=review_projection(row)
        self.assertNotIn('review_rubric',output); self.assertEqual(output['review_revision'],review_revision(row))

    def test_missing_and_invalid_revision(self):
        for bad in (None,'','a'*63,'A'*64,True,[],'b'*64):
            with self.subTest(bad=bad), self.assertRaises(GradingConflictError):require_review_revisions([fixture()],{1:bad})

    def test_missing_submission(self):
        with self.assertRaises(NotFoundError):require_review_revisions([fixture()],{2:review_revision(fixture(2))})

    def test_snapshot_query_binds_ids_and_excludes_source_preview(self):
        with patch.object(repository,'fetch_all',return_value=[]) as query:
            repository.get_assignment_submissions(28,[1,2])
            sql,params=query.call_args.args
            self.assertIn('s.ASSIGNMENT_ID=? AND s.SUBMISSION_ID IN (?,?)',sql)
            self.assertNotIn('SUBMISSION_TEXT',sql)
            self.assertIn('REVIEW_RUBRIC',sql);self.assertEqual(params,(28,1,2))
            repository.get_assignment_submissions(28)
            sql,params=query.call_args.args
            self.assertIn('SUBMISSION_PREVIEW',sql);self.assertEqual(params,(28,))

    def test_snapshot_bound(self):
        with patch.object(repository,'fetch_all') as query:
            for ids in ([], list(range(101))):
                with self.assertRaises(ValueError):repository.get_assignment_submissions(28,ids)
            query.assert_not_called()


class ReviewTransactionTests(unittest.TestCase):
    def setUp(self):
        self.rows={i:fixture(i) for i in (1,2)}
        self.assignment=dict(assignment_id=28,offering_id=3,component_id=None,practice_max_marks=10,
                             official_max_marks=None,has_rubric='N')
        self.rubric=None; self.events=[]; self.active=False
        self.stack=contextlib.ExitStack();self.addCleanup(self.stack.close)
        for mod in (services,workflows):
            self.stack.enter_context(patch.object(mod,'get_assignment',side_effect=lambda *_:dict(self.assignment)))
            self.stack.enter_context(patch.object(mod,'instructor_owns_offering',return_value=True))
            self.stack.enter_context(patch.object(mod,'oracle_transaction',self.transaction))
            self.stack.enter_context(patch.object(mod,'get_assignment_submissions',side_effect=self.read))
            self.stack.enter_context(patch.object(mod,'record_submission_feedback',side_effect=self.write))
        self.stack.enter_context(patch.object(services,'lock_assignment_for_submission',side_effect=self.lock))
        self.stack.enter_context(patch.object(workflows,'fetch_one',side_effect=self.fetch))
        self.stack.enter_context(patch.object(workflows,'execute',side_effect=self.rubric_write))

    @contextlib.contextmanager
    def transaction(self):
        before=copy.deepcopy(self.rows); self.active=True;self.events.append('begin')
        try:yield
        except Exception:self.rows=before;self.events.append('rollback');raise
        else:self.events.append('commit')
        finally:self.active=False

    def lock(self,*_):
        self.assertTrue(self.active);self.events.append('lock');return {'assignment_id':28}

    def fetch(self,sql,params):
        self.assertTrue(self.active)
        if 'RUBRIC_CONFIG' in sql:return {'rubric_config':self.rubric}
        if 'ASSIGNMENT_SUBMISSION' in sql:return {'submission_id':params[1]} if params[1] in self.rows else None
        return self.lock()

    def read(self,aid,ids=None):
        self.events.append('read')
        return [dict(self.rows[sid]) for sid in (ids or self.rows) if sid in self.rows]

    def write(self,aid,sid,feedback,practice_marks=None,set_marks=False):
        self.assertTrue(self.active); self.events.append(('write',sid))
        if sid not in self.rows:return 0
        self.rows[sid]['feedback']=feedback
        if set_marks:self.rows[sid]['practice_marks']=practice_marks
        return 1

    def rubric_write(self,sql,args):
        self.assertTrue(self.active);sid=args[-1];self.events.append(('rubric',sid))
        row=self.rows[sid];row.update(rubric_scores=args[0],rubric_total=args[1],feedback=args[2])
        if 'PRACTICE_MARKS' in sql:row['practice_marks']=args[3]
        return 1

    def token(self,sid):return review_revision(self.rows[sid])
    def feedback(self,token,marks=3):return services.AssignmentService.give_feedback(9,28,1,'Changed',marks,True,token)
    def batch(self,*ids):return [dict(submission_id=i,feedback='New',review_revision=self.token(i)) for i in ids]
    def configure_rubric(self,official=False):
        self.rubric=json.dumps(normalize_rubric({'criteria':[{'id':'a','name':'A','max_points':10}]}))
        self.assignment['has_rubric']='Y'
        for row in self.rows.values():row['review_rubric']=self.rubric
        if official:
            self.assignment.update(component_id=6,official_max_marks=10,practice_max_marks=None)
            for row in self.rows.values():row.update(component_id=6,official_max_marks=10,practice_max_marks=None,practice_marks=None)

    def test_individual_success_returns_current_revision(self):
        initial=self.token(1);result=self.feedback(initial)
        self.assertNotEqual(initial,result['review_revision']);self.assertEqual(result['review_revision'],self.token(1))
        self.assertEqual(self.events,['begin','lock','read',('write',1),'read','commit'])

    def test_individual_stale_and_missing_revision_rejected(self):
        token=self.token(1);self.feedback(token)
        for bad in (token,None):
            self.events.clear()
            with self.assertRaises(GradingConflictError):self.feedback(bad)
            self.assertEqual(self.events,['begin','lock','read','rollback'])

    def test_bulk_stale_second_row_prevents_every_write(self):
        batch=self.batch(1,2);self.rows[2]['feedback']='Other instructor'
        with self.assertRaises(GradingConflictError):workflows.AssignmentWorkflow.bulk_feedback(28,9,batch)
        self.assertEqual(self.rows[1]['feedback'],'Original');self.assertFalse(any(isinstance(e,tuple) for e in self.events))

    def test_bulk_success_returns_fresh_revisions(self):
        batch=self.batch(1,2);out=workflows.AssignmentWorkflow.bulk_feedback(28,9,batch)
        self.assertEqual(out['review_revisions'],{'1':self.token(1),'2':self.token(2)})
        self.assertEqual(self.events.count('read'),2);self.assertFalse(out['official_marks_updated'])

    def test_bulk_missing_row_never_writes(self):
        batch=self.batch(1,2);del self.rows[2]
        with self.assertRaises(NotFoundError):workflows.AssignmentWorkflow.bulk_feedback(28,9,batch)
        self.assertFalse(any(isinstance(e,tuple) for e in self.events))

    def test_bulk_rechecks_ownership(self):
        workflows.instructor_owns_offering.side_effect=[True,False]
        with self.assertRaises(PermissionDeniedError):workflows.AssignmentWorkflow.bulk_feedback(28,9,self.batch(1))
        self.assertEqual(self.events,['begin','lock','rollback'])

    def test_bulk_rejects_lossy_identifiers(self):
        for sid in (True,1.2,'²','9'*39):
            with self.subTest(sid=sid),self.assertRaises(ValidationError):workflows.AssignmentWorkflow.bulk_feedback(28,9,[dict(submission_id=sid,feedback='New',review_revision=self.token(1))])
        self.assertEqual(self.events,[])

    def test_bulk_write_failure_rolls_back_prior_write(self):
        def fail_second(aid,sid,*args):return self.write(aid,sid,*args) if sid==1 else 0
        workflows.record_submission_feedback.side_effect=fail_second
        with self.assertRaises(ValidationError):workflows.AssignmentWorkflow.bulk_feedback(28,9,self.batch(1,2))
        self.assertEqual(self.rows[1]['feedback'],'Original');self.assertEqual(self.events[-1],'rollback')

    def test_rubric_stale_revision_never_writes(self):
        self.configure_rubric();old=self.token(1);self.rows[1]['feedback']='Other instructor'
        with self.assertRaises(GradingConflictError):workflows.AssignmentWorkflow.grade(28,1,9,{'a':8},'New',old)
        workflows.execute.assert_not_called()

    def test_rubric_reconciles_with_current_maximum(self):
        self.configure_rubric(official=True);self.assignment['official_max_marks']=12;self.rows[1]['official_max_marks']=12
        with self.assertRaises(ValidationError):workflows.AssignmentWorkflow.grade(28,1,9,{'a':8},'New',self.token(1))
        workflows.execute.assert_not_called()

    def test_official_rubric_does_not_update_practice_or_official_marks(self):
        self.configure_rubric(official=True);out=workflows.AssignmentWorkflow.grade(28,1,9,{'a':0},'New',self.token(1))
        self.assertEqual(out['rubric_total'],0);self.assertIsNone(self.rows[1]['practice_marks'])
        sql=workflows.execute.call_args.args[0];self.assertNotIn('STUDENT_MARK',sql);self.assertNotIn('PRACTICE_MARKS',sql)
        self.assertEqual(out['review_revision'],self.token(1))

    def test_csv_roundtrip_keeps_revisions_and_blocks_old_file(self):
        csv_text=workflows.AssignmentWorkflow.review_csv(28,9)
        exported=list(csv.DictReader(io.StringIO(csv_text)));self.assertEqual(exported[0]['review_revision'],self.token(1))
        self.rows[2]['feedback']='Changed elsewhere'
        with self.assertRaises(GradingConflictError):workflows.AssignmentWorkflow.import_csv(28,9,csv_text)
        with self.assertRaises(ValidationError):workflows.AssignmentWorkflow.import_csv(28,9,'submission_id,feedback\n1,Old\n')
        self.assertFalse(any(isinstance(e,tuple) for e in self.events))

    def test_rubric_csv_is_feedback_only(self):
        self.configure_rubric();self.rows[1]['practice_marks']=6
        exported=list(csv.DictReader(io.StringIO(workflows.AssignmentWorkflow.review_csv(28,9))))
        self.assertEqual(exported[0]['practice_marks'],'')
        workflows.AssignmentWorkflow.import_csv(28,9,workflows.AssignmentWorkflow.review_csv(28,9))
        self.assertEqual(self.rows[1]['practice_marks'],6)

    def test_instructor_list_adds_revision_after_authorization(self):
        rows=services.AssignmentService.instructor_submissions(28,9)
        self.assertEqual(rows[0]['review_revision'],self.token(1))
        services.instructor_owns_offering.return_value=False
        with self.assertRaises(PermissionDeniedError):services.AssignmentService.instructor_submissions(28,9)
