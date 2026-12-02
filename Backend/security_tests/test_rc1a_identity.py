"""RC1-A: portable API, signed-token and transaction contract tests.
No Oracle connection. Native pyodbc is never invoked by this suite.
"""
import contextlib
import copy
import os
import sys
import types
import unittest
from decimal import Decimal
from datetime import datetime, timedelta, timezone
from unittest.mock import patch, Mock
from uuid import uuid4

# Use actual Django/DRF routing and JWT parsing, not their mock replacements.
# On Linux the supplied dependency bundle lacks a native ODBC extension.
try:
    import pyodbc
except ImportError:
    pyodbc = types.ModuleType('pyodbc')
    pyodbc.Error = type('DriverError', (Exception,), {})
    pyodbc.connect = Mock(side_effect=AssertionError('Unexpected native database access'))
    sys.modules['pyodbc'] = pyodbc
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'edusphere.settings')
os.environ['DJANGO_SECRET_KEY'] = 'rc1a-portable-test-key-not-for-deployment'
os.environ['JWT_SECRET'] = 'rc1a-portable-test-signing-key-not-for-deployment'
import django
django.setup()
import jwt
from django.conf import settings
from django.urls import get_resolver, URLResolver
from rest_framework.test import APIRequestFactory
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.permissions import IsAuthenticated
from accounts import authentication, registration, views
from accounts.tokens import decode_token, create_access_token, create_refresh_token
from accounts.permissions import HasRole, IsAdmin
from administration.services import _positive_int, _money_number, _required
from core.exceptions import ValidationError, PermissionDeniedError, BusinessRuleError, NotFoundError


class AdminValidationTests(unittest.TestCase):
    def test_integral_values(self):
        for value in (1, 2.0, Decimal('3.00'), ' 004 '):
            self.assertEqual(_positive_int(value, 'id'), int(value))

    def test_lossy_values(self):
        for value in (True, False, 1.9, Decimal('1.2'), float('inf'), float('nan'), '1e2', '1_2', '9'*39, 0, -1, [], {}):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                _positive_int(value, 'id')

    def test_nonfinite_amounts(self):
        for value in ('NaN', 'sNaN', '-Infinity', 'Infinity', float('nan'), True):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                _money_number(value, 'weight', True)

    def test_zero_rules(self):
        self.assertEqual(_money_number('0', 'amount', True), Decimal(0))
        with self.assertRaises(ValidationError):
            _money_number('0', 'amount')

    def test_payload_shape(self):
        for value in ([], 1, 'data', None):
            with self.assertRaises(ValidationError):
                _required(value, 'id')


class TokenTests(unittest.TestCase):
    def setUp(self):
        self.sid = str(uuid4())
        now = datetime.now(timezone.utc)
        self.claims = dict(sub='17', sid=self.sid, type='access', iat=now, exp=now+timedelta(minutes=5), jti=str(uuid4()))

    def signed(self, **updates):
        return jwt.encode({**self.claims, **updates}, settings.JWT_SECRET, algorithm='HS256')

    def test_existing_tokens(self):
        self.assertEqual(decode_token(create_access_token({'user_id':17}, sid=self.sid), 'access')['sub'], '17')
        self.assertEqual(decode_token(create_refresh_token({'user_id':17}, sid=self.sid, generation=0), 'refresh')['gen'], 0)

    def test_noncanonical_subjects(self):
        for value in ('0', '-1', '017', ' 17', '1.0', '1e2', '2147483648', '9'*40, 17, True, None):
            with self.subTest(value=value), self.assertRaises(jwt.InvalidTokenError):
                decode_token(self.signed(sub=value), 'access')

    def test_invalid_session_ids(self):
        for value in (None, 1, '', self.sid.upper(), '{'+self.sid+'}', 'not-a-uuid'):
            with self.subTest(value=value), self.assertRaises(jwt.InvalidTokenError):
                decode_token(self.signed(sid=value), 'access')

    def test_refresh_generation(self):
        for value in (None, -1, True, '0', 1.5, 1000001):
            with self.subTest(value=value), self.assertRaises(jwt.InvalidTokenError):
                decode_token(self.signed(type='refresh', gen=value), 'refresh')
        self.assertEqual(decode_token(self.signed(type='refresh', gen=1000000), 'refresh')['gen'], 1000000)

    def test_invalid_claims_do_not_query_user(self):
        request = APIRequestFactory().get('/', HTTP_AUTHORIZATION='Bearer '+self.signed(sub='017'))
        with patch.object(authentication, 'get_user_by_id') as user:
            with self.assertRaises(AuthenticationFailed):
                authentication.LMSJWTAuthentication().authenticate(request)
            user.assert_not_called()

    def test_identity_role_and_session_boundaries(self):
        request = APIRequestFactory().get('/', HTTP_AUTHORIZATION='Bearer '+self.signed())
        base = dict(user_id=17, username='learner', email='test@example.org', role='STUDENT', account_status='ACTIVE')
        with patch.object(authentication, 'get_user_by_id', return_value=base) as user, patch.object(authentication, 'session_is_active', return_value=True) as session, patch.object(authentication, 'get_student_id_by_user_id', return_value=Decimal('9.0')) as student, patch.object(authentication, 'get_instructor_id_by_user_id', return_value=11):
            auth = authentication.LMSJWTAuthentication()
            principal, _ = auth.authenticate(request)
            self.assertEqual(principal.student_id, 9)
            self.assertIsNone(principal.instructor_id)
            student.return_value = None
            with self.assertRaises(AuthenticationFailed): auth.authenticate(request)
            user.return_value = {**base, 'role':'ADMIN'}
            principal, _ = auth.authenticate(request)
            self.assertEqual(principal.role, 'ADMIN')
            user.return_value = {**base, 'role':'INSTRUCTOR'}
            self.assertEqual(auth.authenticate(request)[0].instructor_id, 11)
            user.return_value = {**base, 'role':'UNKNOWN'}
            with self.assertRaises(AuthenticationFailed): auth.authenticate(request)
            user.return_value = {**base, 'user_id':18}
            session.reset_mock()
            with self.assertRaises(AuthenticationFailed): auth.authenticate(request)
            session.assert_not_called()
            user.return_value = base
            session.return_value = False
            with self.assertRaises(AuthenticationFailed): auth.authenticate(request)

    def test_login_status_recheck(self):
        user = dict(user_id=17, account_status='ACTIVE', password_hash='mock')
        request = APIRequestFactory().post('/', {'username':'test','password':'password'}, format='json')
        with patch.object(views, 'get_user_by_username', return_value=user), patch.object(views, 'check_password', return_value=True), patch.object(views, 'update_last_login'), patch.object(views, 'get_user_by_id', return_value={**user,'account_status':'LOCKED'}), patch.object(views, 'start_session') as start:
            response = views.LoginView.as_view()(request)
            self.assertEqual(response.status_code, 403)
            start.assert_not_called()

    def test_login_password_change_recheck(self):
        user = dict(user_id=17, account_status='ACTIVE', password_hash='old')
        request = APIRequestFactory().post('/', {'username':'test','password':'password'}, format='json')
        with patch.object(views, 'get_user_by_username', return_value=user), patch.object(views, 'check_password', return_value=True), patch.object(views, 'update_last_login'), patch.object(views, 'get_user_by_id', return_value={**user,'password_hash':'new'}), patch.object(views, 'start_session') as start:
            response = views.LoginView.as_view()(request)
            self.assertEqual(response.status_code, 401)
            start.assert_not_called()


class SignupTests(unittest.TestCase):
    def setUp(self):
        self.data = dict(username='learner', password='  exact-password  ', email='Test@example.org', student_name='Test Learner', admission_no='A-001', program_id=2, phone='', batch='')
        self.program = self.enterContext(patch.object(registration,'get_program',return_value={'program_id':2}))
        self.enterContext(patch.object(registration,'_ensure_unique_identity'))
        self.hash = self.enterContext(patch.object(registration,'make_password',return_value='hash'))
        self.create = self.enterContext(patch.object(registration,'create_student_account'))

    def test_signup_preserves_password_and_forces_inactive(self):
        registration.register_student({**self.data,'role':'ADMIN','account_status':'ACTIVE','student_status':'ACTIVE'})
        self.hash.assert_called_once_with(self.data['password'])
        record = self.create.call_args.args[2]
        self.assertEqual(record['account_status'],'INACTIVE')
        self.assertEqual(record['student_status'],'INACTIVE')
        self.assertEqual(record['email'],'test@example.org')
        self.assertIsNone(record['phone'])
        self.assertNotIn('role',record)

    def test_malformed_values_before_db(self):
        for key,value in [('username',12345),('student_name',{}),('password',123456789012),('phone',[]),('batch','a'*21),('phone','1'*21),('email','a'*121),('admission_no','A\x00B'),('program_id',1.5),('program_id',True),('student_name','  ')]:
            with self.subTest(key=key,value=value), self.assertRaises(ValidationError):
                registration.register_student({**self.data,key:value})
        self.program.assert_not_called(); self.create.assert_not_called()

    def test_program_missing(self):
        self.program.return_value=None
        with self.assertRaises(NotFoundError): registration.register_student(self.data)
        self.create.assert_not_called()


class ApprovalTests(unittest.TestCase):
    def setUp(self):
        self.state = dict(user_id=17,role='STUDENT',account_status='INACTIVE',student_status='INACTIVE')
        self.events = []
        @contextlib.contextmanager
        def tx():
            snapshot=copy.deepcopy(self.state)
            self.events.append('begin')
            try: yield
            except Exception:
                self.state.update(snapshot);self.events.append('rollback');raise
            else: self.events.append('commit')
        def read(sql,params):
            self.assertIn('FOR UPDATE OF s.STUDENT_STATUS, u.ACCOUNT_STATUS',sql)
            self.assertEqual(params,(9,));self.events.append('lock');return self.state.copy()
        def write(sql,params):
            self.events.append('write')
            if 'SET STUDENT_STATUS' in sql:
                self.assertIn("AND STUDENT_STATUS='INACTIVE'",sql);self.state['student_status']='ACTIVE'
            else:
                self.assertIn("AND ROLE='STUDENT' AND ACCOUNT_STATUS='INACTIVE'",sql);self.state['account_status']='ACTIVE'
            return 1
        self.read=self.enterContext(patch.object(registration,'fetch_one',side_effect=read))
        self.write=self.enterContext(patch.object(registration,'execute',side_effect=write))
        self.enterContext(patch('database.connection.oracle_transaction',tx))
        self.audit=self.enterContext(patch('core.audit.log_activity',side_effect=lambda *args:self.events.append('audit')))

    def approve(self): return registration.activate_student(9,1,'ADMIN')

    def test_approval_lock_and_repeat(self):
        self.approve()
        self.assertEqual(self.events,['begin','lock','write','write','audit','commit'])
        with self.assertRaises(BusinessRuleError): self.approve()
        self.assertEqual(self.write.call_count,2);self.audit.assert_called_once()

    def test_nonadmin_before_db(self):
        for role in ('STUDENT','INSTRUCTOR',None):
            with self.assertRaises(PermissionDeniedError): registration.activate_student(9,1,role)
        self.read.assert_not_called();self.write.assert_not_called();self.assertEqual(self.events,[])

    def test_nonpending_states(self):
        for field,value in [('student_status','SUSPENDED'),('student_status','WITHDRAWN'),('student_status','GRADUATED'),('account_status','LOCKED'),('role','INSTRUCTOR')]:
            before=self.state.copy();self.state[field]=value
            with self.assertRaises(BusinessRuleError): self.approve()
            self.state.update(before)
        self.write.assert_not_called()

    def test_missing_row(self):
        self.read.side_effect=None;self.read.return_value=None
        with self.assertRaises(NotFoundError): self.approve()
        self.write.assert_not_called()

    def test_failed_second_update_rolls_back(self):
        original=self.write.side_effect
        self.write.side_effect=lambda sql,params: original(sql,params) if 'SET STUDENT_STATUS' in sql else 0
        with self.assertRaises(BusinessRuleError): self.approve()
        self.assertEqual(self.state['student_status'],'INACTIVE');self.assertEqual(self.events[-1],'rollback');self.audit.assert_not_called()

    def test_audit_error_rolls_back(self):
        self.audit.side_effect=RuntimeError('audit unavailable')
        with self.assertRaises(RuntimeError): self.approve()
        self.assertEqual(self.state['student_status'],'INACTIVE');self.assertEqual(self.state['account_status'],'INACTIVE')
        self.assertEqual(self.events[-1],'rollback')


class RouteBoundaryTests(unittest.TestCase):
    def test_public_routes_allowlist(self):
        public={'api/health/','api/version/','api/auth/login/','api/auth/refresh/','api/auth/signup/','api/auth/public-programs/'}
        observed=set();protected=[]
        def walk(patterns,prefix=''):
            for item in patterns:
                route=prefix+str(item.pattern)
                if isinstance(item,URLResolver): walk(item.url_patterns,route);continue
                cls=item.callback.cls
                perms=cls.permission_classes
                if route in public:
                    observed.add(route);self.assertFalse(perms,route);self.assertFalse(cls.authentication_classes,route)
                else:
                    protected.append(route)
                    self.assertIn(authentication.LMSJWTAuthentication,cls.authentication_classes,route)
                    anonymous = types.SimpleNamespace(user=None)
                    self.assertTrue(any(not p.has_permission(anonymous,cls()) for p in cls().get_permissions()),route)
        walk(get_resolver().url_patterns)
        self.assertEqual(observed,public)
        self.assertGreater(len(protected),100)
        print(f'RC1-A route boundary audit: {len(protected)} protected, {len(observed)} intentionally public')

    def test_approval_endpoint_role_permission(self):
        from administration.compliance_views import StudentApprovalView
        self.assertIn(IsAdmin, StudentApprovalView.permission_classes)
