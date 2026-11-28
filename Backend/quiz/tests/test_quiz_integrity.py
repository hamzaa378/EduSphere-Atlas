"""Offline contract checks, without Oracle or Django requirements."""
import importlib.util
import sys
import types
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

PATH = Path(__file__).resolve().parents[1] / 'integrity.py'

class ValidationError(Exception): pass
class PermissionDeniedError(Exception): pass
class NotFoundError(Exception): pass
class BusinessRuleError(Exception): pass

class IntegrityTests(unittest.TestCase):
    def setUp(self):
        self.logs=[]
        self.attempt={'attempt_id':165,'student_id':3,'quiz_id':5,'submitted_at':None}
        self.owns=True

        core=types.ModuleType('core'); core.__path__=[]
        audit=types.ModuleType('core.audit')
        audit.log_activity=lambda uid,typ,desc: self.logs.append((uid,typ,desc))
        ex=types.ModuleType('core.exceptions')
        for name,cls in [('ValidationError',ValidationError),('BusinessRuleError',BusinessRuleError),('PermissionDeniedError',PermissionDeniedError),('NotFoundError',NotFoundError)]:setattr(ex,name,cls)
        db=types.ModuleType('database'); db.__path__=[]
        query=types.ModuleType('database.query')
        query.fetch_one=self.fetch_one
        schema=types.ModuleType('database.schema')
        schema.object_name=lambda name: name
        repo=types.ModuleType('quiz.repository')
        repo.get_attempt=lambda attempt_id: self.attempt if attempt_id==165 else None
        repo.get_quiz_context=lambda quiz_id: {'offering_id':3} if quiz_id==5 else None
        assignment_repo=types.ModuleType('assignments.repository')
        assignment_repo.instructor_owns_offering=lambda _instructor,offering: self.owns and offering==3
        assignments=types.ModuleType('assignments');assignments.__path__=[]
        self.modules={
            'core':core,'core.audit':audit,'core.exceptions':ex,
            'database':db,'database.query':query,'database.schema':schema,
            'quiz.repository':repo,'assignments':assignments,'assignments.repository':assignment_repo,
        }
        self.patch=patch.dict(sys.modules,self.modules)
        self.patch.start()
        spec=importlib.util.spec_from_file_location('quiz.integrity',PATH)
        self.mod=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.mod)

    def tearDown(self):
        self.patch.stop()

    def fetch_one(self,sql,params):
        if 'FROM STUDENT' in sql:
            return {'user_id':23} if params[0]==3 else None
        if 'ACTIVITY_LOG' in sql:
            uid=params[0]
            if 'AND ACTIVITY_TYPE=? AND ACTIVITY_DESCRIPTION LIKE ?' in sql:
                kind=params[1]
                prefix=params[2].removesuffix('%')
            else:
                prefix=params[1].removesuffix('%')
                kind=params[2] if len(params)==3 else None
            count=sum(1 for x in self.logs if x[0]==uid and x[2].startswith(prefix) and (kind is None or x[1]==kind))
            return {'total':count}
        raise RuntimeError('Unexpected query')

    def record(self,kind='TAB_HIDDEN',**overrides):
        args={'user_id':23,'student_id':3,'attempt_id':165,'kind':kind,'event_id':str(uuid.uuid4()),'question_id':None}
        args.update(overrides)
        return self.mod.record_integrity_event(**args)

    def test_event_count_and_uuid_idempotency(self):
        token=str(uuid.uuid4())
        self.assertEqual(self.record(event_id=token)['tab_hidden'],1)
        self.assertEqual(self.record(event_id=token)['tab_hidden'],1)
        self.assertEqual(len(self.logs),1)
        self.assertEqual(self.record(kind='PASTE_BLOCKED',question_id=78)['paste_blocked'],1)
        self.assertNotIn('source',repr(self.logs))

    def test_student_cannot_write_another_students_events(self):
        with self.assertRaises(PermissionDeniedError):self.record(student_id=99)
        self.assertEqual(len(self.logs),0)

    def test_submitted_attempt_cannot_receive_events(self):
        self.attempt['submitted_at']='2026-11-03'
        with self.assertRaises(BusinessRuleError):self.record()

    def test_bad_payload_rejected(self):
        for overrides in [{'event_id':'not-a-uuid'}, {'kind':'INTERNAL_CHANGE'}, {'question_id':-1}]:
            with self.subTest(overrides=overrides):
                with self.assertRaises(ValidationError):self.record(**overrides)

    def test_instructor_summary_scoped_to_course(self):
        self.record()
        self.assertEqual(self.mod.instructor_integrity_summary('INSTRUCTOR',7,165)['tab_hidden'],1)
        self.owns=False
        with self.assertRaises(PermissionDeniedError):self.mod.instructor_integrity_summary('INSTRUCTOR',7,165)
        with self.assertRaises(PermissionDeniedError):self.mod.instructor_integrity_summary('STUDENT',7,165)

if __name__=='__main__':unittest.main()
