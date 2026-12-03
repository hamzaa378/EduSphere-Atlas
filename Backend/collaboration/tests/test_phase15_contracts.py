"""Offline tests for Phase 15 validation and access-control boundaries.
No Django, Oracle, Docker or migrations are used by this unit test.
"""
import importlib.util
import pathlib
import sys
import types
import unittest
from unittest.mock import patch
from contextlib import nullcontext

HERE=pathlib.Path(__file__).resolve()
BACKEND=HERE.parents[2]
sys.path.insert(0,str(BACKEND))

class ValidationError(Exception): pass
class PermissionDeniedError(Exception): pass
class NotFoundError(Exception): pass
class BusinessRuleError(Exception): pass

for name in ('database','database.query','database.connection','database.schema','core','core.exceptions'):
    sys.modules.setdefault(name,types.ModuleType(name))
sys.modules['database.query'].fetch_one=lambda *a,**kw: None
sys.modules['database.query'].fetch_all=lambda *a,**kw: []
sys.modules['database.query'].execute=lambda *a,**kw: 1
sys.modules['database.connection'].oracle_transaction=lambda: nullcontext()
sys.modules['database.schema'].object_name=lambda s:s
for cls in (ValidationError,PermissionDeniedError,NotFoundError,BusinessRuleError): setattr(sys.modules['core.exceptions'],cls.__name__,cls)

spec=importlib.util.spec_from_file_location('phase15_services', BACKEND/'collaboration'/'services.py')
svc=importlib.util.module_from_spec(spec)
spec.loader.exec_module(svc)
# Original fixture models the default disabled optional marker store.
svc._annotate_read_status=lambda user,oid,rows:None

class User:
    def __init__(self,role,student_id=None,instructor_id=None):
        self.role=role
        self.student_id=student_id
        self.instructor_id=instructor_id
        self.user_id=23

class ContractTests(unittest.TestCase):
    def test_positive_ids(self):
        self.assertEqual(svc.positive('82'),82)
        for val in ('0','-2','1.2','2 or 1=1',True,None,''):
            with self.subTest(val=val),self.assertRaises(ValidationError):svc.positive(val)

    def test_content_bounded(self):
        self.assertEqual(svc.content('  hello  ','body',10),'hello')
        for val in (None,12,'','x'*11):
            with self.subTest(val=val),self.assertRaises(ValidationError):svc.content(val,'body',10)

    def test_bookmarks_internal_only(self):
        item={'item_kind':'BOOKMARK','title':'Week 2','body':'Read lecture','resource_path':'/offerings/82?tab=materials'}
        self.assertEqual(svc.clean_item(item)[3],item['resource_path'])
        for path in ('https://evil.test','//evil.test','javascript:alert(1)','/offerings/abc','/offerings/82\\evil'):
            with self.subTest(path=path),self.assertRaises(ValidationError):svc.clean_item({**item,'resource_path':path})

    def test_enrollment_check(self):
        user=User('STUDENT',student_id=4)
        with patch.object(svc,'fetch_one',side_effect=[{'offering_id':82,'offering_status':'OPEN'},None]):
            with self.assertRaises(PermissionDeniedError):svc.offering_access(user,82)

    def test_staff_class_ownership(self):
        user=User('INSTRUCTOR',instructor_id=4)
        with patch.object(svc,'fetch_one',side_effect=[{'offering_id':82,'offering_status':'OPEN'},None]):
            with self.assertRaises(PermissionDeniedError):svc.offering_access(user,82,instructor=True)

    def test_closed_student_write_fails(self):
        user=User('STUDENT',student_id=4)
        with patch.object(svc,'fetch_one',side_effect=[{'offering_id':82,'offering_status':'CLOSED'},{'ok':1}]):
            with self.assertRaises(BusinessRuleError):svc.offering_access(user,82,write=True)

    def test_other_team_revisions_private(self):
        user=User('STUDENT',student_id=4)
        with patch.object(svc,'offering_access',return_value={}),patch.object(svc,'fetch_one',side_effect=[{'team_id':10,'offering_id':82,'assignment_id':48,'team_name':'Group','team_status':'OPEN'},None]):
            with self.assertRaises(PermissionDeniedError):svc.team_access(user,10)

    def test_official_assignment_not_group_eligible(self):
        with patch.object(svc,'fetch_one',return_value={'assignment_id':48,'offering_id':82,'component_id':3,'allow_resubmission':'Y'}):
            with self.assertRaises(ValidationError):svc.assigned_practice(48,82)

    def test_no_direct_official_mark_api(self):
        code=(BACKEND/'collaboration'/'services.py').read_text()
        self.assertNotIn('STUDENT_MARK',code)
        self.assertNotIn('ASSIGNMENT_SUBMISSION',code)

if __name__=='__main__':unittest.main()
