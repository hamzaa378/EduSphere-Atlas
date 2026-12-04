"""Portable principal and actual repository SQL tests using synthetic SQLite rows.
Oracle driver and DRF dispatch are separate native/dependency-backed gates.
"""
import ast
import sqlite3
import unittest
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from accounts.principal import LMSPrincipal
from accounts.principal_policy import valid_principal
from core.constants import Roles
from core.exceptions import PermissionDeniedError, NotFoundError, ValidationError
from core.validators import validate_positive_integer

ROOT=Path(__file__).resolve().parents[1]
S=LMSPrincipal(11,'s','s@example.invalid','STUDENT','ACTIVE',21)
T=LMSPrincipal(12,'t','t@example.invalid','INSTRUCTOR','ACTIVE',None,31)
A=LMSPrincipal(13,'a','a@example.invalid','ADMIN','ACTIVE')

def load_function(file, name, env, cls=None):
    tree=ast.parse((ROOT/file).read_text(encoding='utf8'))
    body=next(x.body for x in tree.body if isinstance(x,ast.ClassDef) and x.name==cls) if cls else tree.body
    node=next(x for x in body if isinstance(x,ast.FunctionDef) and x.name==name)
    node.decorator_list=[]
    exec(compile(ast.Module(body=[node],type_ignores=[]),str(file),'exec'),env)
    return env[name]

class PrincipalTests(unittest.TestCase):
    def test_roles(self):
        for p in (S,T,A):
            with self.subTest(role=p.role):
                self.assertTrue(valid_principal(p));self.assertTrue(valid_principal(p,{p.role}));self.assertFalse(valid_principal(p,{'UNKNOWN'}))
    def test_inactive(self):
        for state in ('DISABLED','PENDING','LOCKED',None):self.assertFalse(valid_principal(replace(S,account_status=state)))
    def test_bad_user_id(self):
        for value in (None,True,0,-1,1.2,'1',float('inf'),Decimal('NaN'),2147483648):self.assertFalse(valid_principal(replace(S,user_id=value)))
    def test_ambiguous(self):
        for p in (replace(S,student_id=None),replace(S,instructor_id=2),replace(T,instructor_id=None),replace(T,student_id=3),replace(A,student_id=1),replace(A,instructor_id=2)):self.assertFalse(valid_principal(p))
    def test_unknown_role(self):
        for role in ('student','UNKNOWN',None,[]):self.assertFalse(valid_principal(replace(S,role=role)))
    def test_anonymous(self):
        self.assertFalse(valid_principal(None));self.assertFalse(valid_principal(SimpleNamespace(is_authenticated=False,role='ADMIN')))
    def test_integral_oracle_identity(self):self.assertTrue(valid_principal(replace(S,user_id=Decimal('11'),student_id=21.0)))

class ScopedContentSQLTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:');self.addCleanup(self.db.close);self.db.row_factory=sqlite3.Row
        self.db.executescript('''
        CREATE TABLE ASSIGNMENT (ASSIGNMENT_ID INT, COMPONENT_ID INT, OFFERING_ID INT);
        CREATE TABLE ASSESSMENT_COMPONENT (COMPONENT_ID INT, SCHEME_ID INT);
        CREATE TABLE GRADING_SCHEME (SCHEME_ID INT, OFFERING_ID INT);
        CREATE TABLE ENROLLMENT (STUDENT_ID INT, OFFERING_ID INT, ENROLLMENT_STATUS TEXT);
        CREATE TABLE OFFERING_INSTRUCTOR (OFFERING_ID INT, INSTRUCTOR_ID INT);
        CREATE TABLE ASSIGNMENT_SUBMISSION (SUBMISSION_ID INT, ASSIGNMENT_ID INT, STUDENT_ID INT, SUBMISSION_KIND TEXT, SUBMISSION_TEXT TEXT, SOURCE_LANGUAGE TEXT, SUBMISSION_FILE BLOB, SUBMISSION_FILE_NAME TEXT, SUBMISSION_MIME TEXT);
        INSERT INTO ASSIGNMENT VALUES (1,10,NULL),(2,NULL,200);
        INSERT INTO ASSESSMENT_COMPONENT VALUES (10,20);
        INSERT INTO GRADING_SCHEME VALUES (20,100);
        INSERT INTO ENROLLMENT VALUES (21,100,'ENROLLED'),(22,100,'ENROLLED'),(23,200,'ENROLLED');
        INSERT INTO OFFERING_INSTRUCTOR VALUES (100,31),(100,32),(200,33);
        INSERT INTO ASSIGNMENT_SUBMISSION VALUES (101,1,21,'TEXT','private A',NULL,NULL,NULL,NULL),(102,1,22,'FILE',NULL,NULL,X'ABCD','secret.bin','application/octet-stream'),(201,2,23,'TEXT','private C',NULL,NULL,NULL,NULL);
        ''')
        def fetch(sql,params):
            row=self.db.execute(sql,params).fetchone()
            return {k.lower():row[k] for k in row.keys()} if row else None
        self.fetch=Mock(side_effect=fetch)
        self.read=load_function('assignments/repository.py','get_submission_content',{'fetch_one':self.fetch,'object_name':lambda x:x})
    def test_own_text(self):self.assertEqual(self.read(1,101,student_id=21)['submission_text'],'private A')
    def test_same_course_other_blob(self):self.assertIsNone(self.read(1,102,student_id=21))
    def test_owner_blob(self):self.assertEqual(self.read(1,102,student_id=22)['submission_file'],b'\xab\xcd')
    def test_wrong_parent(self):self.assertIsNone(self.read(2,101,student_id=21))
    def test_other_course(self):self.assertIsNone(self.read(2,201,student_id=21))
    def test_practice(self):self.assertEqual(self.read(2,201,student_id=23)['submission_text'],'private C')
    def test_two_instructors(self):
        for i in (31,32):self.assertEqual(self.read(1,102,instructor_id=i)['submission_file'],b'\xab\xcd')
    def test_foreign_instructor(self):self.assertIsNone(self.read(1,102,instructor_id=33))
    def test_revoked_enrollment(self):
        self.db.execute("UPDATE ENROLLMENT SET ENROLLMENT_STATUS='WITHDRAWN' WHERE STUDENT_ID=21")
        self.assertIsNone(self.read(1,101,student_id=21))
    def test_revoked_instructor(self):
        self.db.execute('DELETE FROM OFFERING_INSTRUCTOR WHERE INSTRUCTOR_ID=31')
        self.assertIsNone(self.read(1,101,instructor_id=31));self.assertIsNotNone(self.read(1,101,instructor_id=32))
    def test_no_or_double_scope(self):
        for kw in ({},{'student_id':21,'instructor_id':31},{'student_id':True},{'instructor_id':0}):
            with self.subTest(kw=kw),self.assertRaises(ValueError):self.read(1,101,**kw)
        self.fetch.assert_not_called()

class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.env=dict(Roles=Roles,PermissionDeniedError=PermissionDeniedError,NotFoundError=NotFoundError,ValidationError=ValidationError,validate_positive_integer=validate_positive_integer,get_assignment=Mock(return_value={'offering_id':100}),student_has_assignment_offering=Mock(return_value=True),instructor_owns_offering=Mock(return_value=True),get_submission_content=Mock(return_value={'submission_id':101,'student_id':21}))
        self.call=load_function('assignments/services.py','submission_content',self.env,'AssignmentService')
    def test_role_denial_precedes_lookup(self):
        with self.assertRaises(PermissionDeniedError):self.call('ADMIN',None,None,1,101)
        self.env['get_assignment'].assert_not_called()
    def test_bad_identity_precedes_lookup(self):
        for role,sid,iid in [('STUDENT',None,None),('STUDENT',True,None),('INSTRUCTOR',None,0)]:
            with self.assertRaises(PermissionDeniedError):self.call(role,sid,iid,1,101)
        self.env['get_assignment'].assert_not_called()
    def test_student_scope(self):
        self.call('STUDENT',21,None,1,101);self.env['get_submission_content'].assert_called_once_with(1,101,student_id=21,instructor_id=None)
    def test_instructor_scope(self):
        self.call('INSTRUCTOR',None,31,1,101);self.env['get_submission_content'].assert_called_once_with(1,101,student_id=None,instructor_id=31)
    def test_membership_revoked(self):
        self.env['get_submission_content'].return_value=None
        with self.assertRaises(NotFoundError):self.call('STUDENT',21,None,1,101)
    def test_repository_wrong_student(self):
        self.env['get_submission_content'].return_value={'submission_id':101,'student_id':22}
        with self.assertRaises(PermissionDeniedError):self.call('STUDENT',21,None,1,101)
    def test_repository_wrong_id(self):
        self.env['get_submission_content'].return_value={'submission_id':102,'student_id':21}
        with self.assertRaises(NotFoundError):self.call('STUDENT',21,None,1,101)
    def test_foreign_instructor_not_read(self):
        self.env['instructor_owns_offering'].return_value=False
        with self.assertRaises(PermissionDeniedError):self.call('INSTRUCTOR',None,33,1,101)
        self.env['get_submission_content'].assert_not_called()
