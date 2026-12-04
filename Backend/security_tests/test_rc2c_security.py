"""Portable actual permission matrix and security service regression tests."""
import base64,contextlib,io,json,os,sys,types,unittest,zipfile
from pathlib import Path
from unittest.mock import Mock,patch
from uuid import uuid4
try:import pyodbc
except ImportError:
    pyodbc=types.ModuleType('pyodbc');pyodbc.Error=type('DriverError',(Exception,),{});pyodbc.connect=Mock(side_effect=AssertionError('Unexpected Oracle access'));sys.modules['pyodbc']=pyodbc
os.environ.setdefault('DJANGO_SETTINGS_MODULE','edusphere.settings')
os.environ['DJANGO_SECRET_KEY']='rc2c-portable-test-key-not-for-deployment'
os.environ['JWT_SECRET']='rc2c-portable-test-signing-key-not-for-deployment'
import django;django.setup()
from django.test import override_settings
from rest_framework.test import APIRequestFactory,force_authenticate
from accounts import shared_security as shared,auth_sessions as sessions,repository,views,authentication,admission
from accounts.tokens import create_access_token,decode_token
from accounts.principal import LMSPrincipal
from core.exceptions import ValidationError,PermissionDeniedError
from assignments.upload_policy import inspect_upload
from assignments.services import AssignmentService
from security_tests.rc2c_role_matrix import inventory,PUBLIC

USER=dict(user_id=17,role='ADMIN',account_status='ACTIVE',password_hash='old')
KEY=b'12345678901234567890'
SEED=base64.b32encode(KEY).decode()

class SharedAdmissionTests(unittest.TestCase):
    @override_settings(AUTH_REDIS_URL='')
    def test_unconfigured_returns_none(self):self.assertIsNone(shared.shared_allow([(('login','global'),600,60)]))
    @override_settings(AUTH_REDIS_URL='redis://example.invalid',AUTH_REDIS_NAMESPACE='test')
    def test_one_atomic_admission(self):
        client=Mock();client.eval.return_value=1
        with patch.object(shared,'_client',return_value=client):self.assertTrue(shared.shared_allow([(('login','global'),600,60),(('login','ip','test'),10,60)]))
        args=client.eval.call_args.args;self.assertEqual(args[:2],(shared.AUTH_SCRIPT,2));self.assertTrue(all(k.startswith('{test}:rate:') for k in args[2:4]));self.assertEqual(args[4:8],(60000,600,60000,10));client.close.assert_called_once()
    @override_settings(AUTH_REDIS_URL='redis://example.invalid')
    def test_outage_denies(self):
        with patch.object(shared,'_client',side_effect=OSError):self.assertFalse(shared.shared_allow([(('login','global'),600,60)]))
    def test_configured_denial_does_not_fallback(self):
        with patch.object(admission,'shared_allow',return_value=False),patch.object(admission.admission,'allow') as local:
            self.assertFalse(views.LoginThrottle().allow_request(types.SimpleNamespace(META={'REMOTE_ADDR':'127.0.0.1'},data={'username':'test'}),None));local.assert_not_called()
    def test_totp_known_vector(self):self.assertEqual(shared.totp(KEY,1),'287082')

@override_settings(ADMIN_MFA_REQUIRED=True,ADMIN_MFA_SECRETS={'17':SEED},AUTH_REDIS_URL='redis://example.invalid')
class MFATests(django.test.SimpleTestCase):
    def test_code_and_replay(self):
        c=Mock();c.eval.side_effect=[1,0]
        with patch.object(shared,'_client',return_value=c):
            marker=shared.verify_mfa(USER,'287082',now=59);self.assertTrue(shared.mfa_claim_valid(USER,{'mfa':marker}));self.assertNotIn(SEED,marker)
            with self.assertRaises(ValueError):shared.verify_mfa(USER,'287082',now=59)
        self.assertEqual(c.eval.call_args.args[-1],1)
    def test_wrong_or_missing_code(self):
        with patch.object(shared,'_client') as client:
            for code in (None,'','111111',123456):
                with self.assertRaises(ValueError):shared.verify_mfa(USER,code,now=59)
            client.assert_not_called()
    def test_mfa_required_on_old_access_and_refresh(self):
        self.assertFalse(shared.mfa_claim_valid(USER,{}));self.assertFalse(shared.mfa_claim_valid(USER,{'mfa':True}));self.assertTrue(shared.mfa_claim_valid({**USER,'role':'STUDENT'},{}))
    def test_secret_rotation_invalidates_claim(self):
        marker=shared._version(USER,KEY)
        with override_settings(ADMIN_MFA_SECRETS={'17':base64.b32encode(b'Z'*20).decode()}):self.assertFalse(shared.mfa_claim_valid(USER,{'mfa':marker}))
    def test_mfa_store_unavailable(self):
        with patch.object(shared,'_client',side_effect=OSError),self.assertRaises(ValueError):shared.verify_mfa(USER,'287082',now=59)
    def test_signed_claim_roundtrip(self):
        marker=shared._version(USER,KEY);token=create_access_token(USER,sid=str(uuid4()),mfa=marker);self.assertTrue(shared.mfa_claim_valid(USER,decode_token(token,'access')))

    def test_actual_admin_login_requires_code_before_session(self):
        req=APIRequestFactory().post('/',{'username':'fixture','password':'valid'},format='json')
        with patch.object(admission,'shared_allow',return_value=True),patch.object(views,'get_user_by_username',return_value=USER),patch.object(views,'check_password',return_value=True),patch.object(views,'start_session') as start:
            self.assertEqual(views.LoginView.as_view()(req).status_code,401);start.assert_not_called()
    def test_actual_access_authentication_denies_legacy_admin_token(self):
        from rest_framework.exceptions import AuthenticationFailed
        token=create_access_token(USER,sid=str(uuid4()));req=APIRequestFactory().get('/',HTTP_AUTHORIZATION='Bearer '+token)
        with patch.object(authentication,'get_user_by_id',return_value=USER),patch.object(authentication,'session_is_active') as active:
            with self.assertRaises(AuthenticationFailed):authentication.LMSJWTAuthentication().authenticate(req)
            active.assert_not_called()
    def test_refresh_cannot_mint_mfa_claim_for_legacy_admin(self):
        from accounts.tokens import create_refresh_token
        sid=str(uuid4());raw=create_refresh_token(USER,sid=sid,generation=0);claims=decode_token(raw,'refresh')
        with patch.object(sessions,'oracle_transaction',contextlib.nullcontext),patch.object(sessions,'lock_account',return_value=USER),patch.object(sessions,'fetch_one') as fetch,patch.object(sessions,'execute') as execute:
            with self.assertRaises(sessions.SessionRejected):sessions.rotate_session(USER,raw,claims)
            fetch.assert_not_called();execute.assert_not_called()

class SessionTests(unittest.TestCase):
    @override_settings(ADMIN_MFA_REQUIRED=False)
    def test_stale_password_rejected_before_insert(self):
        with patch.object(sessions,'oracle_transaction',contextlib.nullcontext),patch.object(sessions,'lock_account',return_value={**USER,'password_hash':'new'}),patch.object(sessions,'execute') as execute:
            with self.assertRaises(sessions.SessionRejected):sessions.start_session(USER)
            execute.assert_not_called()
    @override_settings(ADMIN_MFA_REQUIRED=False)
    def test_session_lock_precedes_insert(self):
        order=[]
        with patch.object(sessions,'oracle_transaction',contextlib.nullcontext),patch.object(sessions,'lock_account',side_effect=lambda _:order.append('lock') or USER),patch.object(sessions,'execute',side_effect=lambda *_:order.append('insert')):
            tokens=sessions.start_session(USER);self.assertIn('refresh',tokens);self.assertEqual(order,['lock','insert'])
    def test_password_reset_revokes_within_transaction(self):
        order=[]
        @contextlib.contextmanager
        def tx():
            order.append('begin');yield;order.append('commit')
        with patch('database.connection.oracle_transaction',tx),patch.object(sessions,'lock_account',side_effect=lambda _:order.append('lock') or USER),patch.object(repository,'execute',side_effect=lambda *_:order.append('password')),patch.object(sessions,'_revoke_all_locked',side_effect=lambda _:order.append('revoke')):repository.set_password_hash(17,'new')
        self.assertEqual(order,['begin','lock','password','revoke','commit'])
    def test_list_excludes_digest_and_foreign_user(self):
        sid=str(uuid4());row=dict(session_id=sid,created_at='created',last_rotated_at=None,expires_at='expires',refresh_hash='never')
        with patch('database.connection.fetch_all',return_value=[row]*101) as fetch:
            data=sessions.list_sessions(17,sid);self.assertEqual(fetch.call_args.args[1],(17,));self.assertEqual(len(data['items']),100);self.assertTrue(data['truncated']);self.assertTrue(data['items'][0]['current']);self.assertNotIn('refresh_hash',data['items'][0])
    def test_revoke_foreign_id_is_scoped(self):
        sid=uuid4();req=APIRequestFactory().post('/',{'user_id':99},format='json');force_authenticate(req,user=LMSPrincipal(17,'student','a@b.invalid','STUDENT','ACTIVE',2),token={'sid':str(uuid4())})
        with patch.object(views,'revoke_session') as revoke:
            self.assertEqual(views.SessionRevokeView.as_view()(req,sid=sid).status_code,204);revoke.assert_called_once_with(17,str(sid))
    def test_logout_all_lock_order(self):
        order=[]
        with patch.object(sessions,'oracle_transaction',contextlib.nullcontext),patch.object(sessions,'lock_account',side_effect=lambda _:order.append('lock') or USER),patch.object(sessions,'execute',side_effect=lambda *_:order.append('revoke')):sessions.revoke_all_sessions(17)
        self.assertEqual(order,['lock','revoke'])

class UploadTests(unittest.TestCase):
    def archive(self,entries):
        out=io.BytesIO()
        with zipfile.ZipFile(out,'w',compression=zipfile.ZIP_DEFLATED) as z:
            for name,body in entries:z.writestr(name,body)
        return out.getvalue()
    def test_valid_pdf_and_text(self):inspect_upload('.pdf',b'%PDF-1.4\n%%EOF');inspect_upload('.py','print("héllo")'.encode())
    def test_disguised_binary(self):
        for suffix,body in [('.pdf',b'MZbinary'),('.txt',b'\x00binary'),('.zip',b'invalid')]:
            with self.subTest(suffix=suffix),self.assertRaises(ValidationError):inspect_upload(suffix,body)
    def test_archive_paths(self):
        for name in ('../x','/absolute','a/../b','C:drive'):
            with self.subTest(name=name),self.assertRaises(ValidationError):inspect_upload('.zip',self.archive([(name,b'x')]))
        # ZipInfo normalizes backslashes when writing on Windows. Construct the
        # unsafe on-wire filename in both headers without using that writer.
        valid=self.archive([('a/b',b'x')])
        self.assertEqual(valid.count(b'a/b'),2)
        inspect_upload('.zip',valid)
        malformed=valid.replace(b'a/b',b'a\\b')
        with zipfile.ZipFile(io.BytesIO(malformed)) as archive:
            self.assertEqual(archive.infolist()[0].orig_filename,'a\\b')
        with self.assertRaises(ValidationError):inspect_upload('.zip',malformed)
    def test_archive_case_collision(self):
        with self.assertRaises(ValidationError):inspect_upload('.zip',self.archive([('A.txt',b'a'),('a.txt',b'b')]))
    def test_zip_ratio_limit(self):
        with self.assertRaises(ValidationError):inspect_upload('.zip',self.archive([('data.txt',b'x'*2000000)]))
    def test_docx_container_structure(self):
        with self.assertRaises(ValidationError):inspect_upload('.docx',self.archive([('x',b'x')]))
        inspect_upload('.docx',self.archive([('[Content_Types].xml',b'x'),('word/document.xml',b'x')]))
    def test_cross_student_attachment_denied(self):
        with patch('assignments.services.get_assignment',return_value={'offering_id':8}),patch('assignments.services.student_has_assignment_offering',return_value=True),patch('assignments.services.get_submission_content',return_value={'student_id':99}):
            with self.assertRaises(PermissionDeniedError):AssignmentService.submission_content('STUDENT',2,None,8,9)
    def test_cross_course_instructor_denied_before_file_query(self):
        with patch('assignments.services.get_assignment',return_value={'offering_id':8}),patch('assignments.services.instructor_owns_offering',return_value=False),patch('assignments.services.get_submission_content') as fetch:
            with self.assertRaises(PermissionDeniedError):AssignmentService.submission_content('INSTRUCTOR',None,2,8,9)
            fetch.assert_not_called()

class RouteMatrixTests(unittest.TestCase):
    def test_all_methods_permission_matrix(self):
        rows=inventory();path=Path(__file__).with_name('rc2c_role_matrix.json');expected=json.loads(path.read_text())
        self.assertEqual(rows,expected)
        for row in rows:
            if row['route'] not in PUBLIC:
                self.assertNotIn('ANONYMOUS',row['allowed']);self.assertNotIn('UNKNOWN',row['allowed'])
        print(f'RC2-C permission matrix: {len(rows)} methods, {len(rows)*5} role decisions; object-level testing separate')

class AdditionalBoundaryTests(unittest.TestCase):
    @override_settings(PRODUCTION_TLS_REQUIRED=True)
    def test_proxy_only_trusted_loopback(self):
        from core.production_ingress import trusted_client,ProductionIngressMiddleware
        request=APIRequestFactory().get('/api/health/',REMOTE_ADDR='127.0.0.1',HTTP_X_FORWARDED_PROTO='https',HTTP_X_ATLAS_CLIENT_IP='192.0.2.20')
        self.assertEqual(trusted_client(request),'192.0.2.20')
        request.META['REMOTE_ADDR']='192.0.2.1';handler=Mock();self.assertEqual(ProductionIngressMiddleware(handler)(request).status_code,403);handler.assert_not_called()
    @override_settings(PRODUCTION_TLS_REQUIRED=True)
    def test_bad_forwarding_rejected(self):
        from core.production_ingress import trusted_client
        request=APIRequestFactory().get('/',REMOTE_ADDR='127.0.0.1',HTTP_X_FORWARDED_PROTO='http',HTTP_X_ATLAS_CLIENT_IP='192.0.2.20');self.assertIsNone(trusted_client(request))
        request.META['HTTP_X_FORWARDED_PROTO']='https';request.META['HTTP_X_ATLAS_CLIENT_IP']='192.0.2.20,192.0.2.21';self.assertIsNone(trusted_client(request))
    @override_settings(PRODUCTION_TLS_REQUIRED=False)
    def test_development_does_not_trust_forwarded_client(self):
        request=APIRequestFactory().get('/',REMOTE_ADDR='127.0.0.1',HTTP_X_FORWARDED_PROTO='https',HTTP_X_ATLAS_CLIENT_IP='192.0.2.20');self.assertEqual(admission.address(request),'127.0.0.1')
    def test_student_blob_query_scoped(self):
        from assignments import repository as r
        with patch.object(r,'fetch_one') as fetch:
            r.get_submission_content(3,4,student_id=8);self.assertIn('AND s.STUDENT_ID=?',fetch.call_args.args[0]);self.assertEqual(fetch.call_args.args[1],(3,4,8))
    def test_staff_view_denies_student_before_service(self):
        from insights.views import OfferingAnalyticsView
        req=APIRequestFactory().get('/');force_authenticate(req,user=LMSPrincipal(17,'fixture','a@b.invalid','STUDENT','ACTIVE',2))
        with patch('insights.views.offering_analytics') as service:
            self.assertEqual(OfferingAnalyticsView.as_view()(req,offering_id=1).status_code,403);service.assert_not_called()
    def test_security_summary_admin_only(self):
        req=APIRequestFactory().get('/');force_authenticate(req,user=LMSPrincipal(17,'fixture','a@b.invalid','INSTRUCTOR','ACTIVE',None,2));self.assertEqual(views.SecuritySummaryView.as_view()(req).status_code,403)
    def test_summary_no_credential_payload(self):
        from core.security_events import security_event,security_summary,EVENTS
        security_event('auth_rejected');security_event('not-an-event');d=security_summary();self.assertEqual(set(d['counts']),EVENTS);self.assertGreater(d['counts']['auth_rejected'],0)
    def test_privilege_classification(self):
        from scripts.rc2c_oracle_privilege_audit import classify
        rows=classify(['CREATE SESSION','CREATE ANY TABLE'],['DBA'],[['OWNER','STUDENT_MARK','DELETE','NO']],[['OWNER','LMS_USER','PASSWORD_HASH','UPDATE','YES']])
        self.assertEqual({r['kind'] for r in rows},{'SYSTEM_PRIVILEGE_REVIEW','ENABLED_ROLE_REVIEW','SENSITIVE_DIRECT_DML_REVIEW','COLUMN_GRANT_OPTION_REVIEW'})

    def test_protected_auth_body_rejects_missing_length(self):
        from core.security_headers import PrivateAPIResponseMiddleware
        request=APIRequestFactory().post('/api/auth/login/',b'',content_type='application/json');handler=Mock()
        self.assertEqual(PrivateAPIResponseMiddleware(handler)(request).status_code,413);handler.assert_not_called()
