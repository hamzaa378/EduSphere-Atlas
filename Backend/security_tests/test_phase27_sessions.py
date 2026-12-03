"""Phase 27 portable contract tests. No Oracle/Django connection is used.

The in-memory DB implements the narrow SQL calls of the new session module;
it tests token lifecycle and replay semantics, NOT Oracle locking behavior.
"""
import contextlib
import copy
import importlib.util
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[1]


class FakeSessionDB:
    def __init__(self):
        self.rows = {}
        self.sql = []
        self.commits = 0
        self.rollbacks = 0

    @contextlib.contextmanager
    def tx(self):
        snap = copy.deepcopy(self.rows)
        try:
            yield
            self.commits += 1
        except Exception:
            self.rows = snap
            self.rollbacks += 1
            raise

    def execute(self, sql, params=()):
        self.sql.append(sql)
        upper = sql.upper()
        if 'INSERT INTO' in upper:
            sid, uid, digest, ttl = params
            assert sid not in self.rows
            self.rows[sid] = dict(session_id=sid, user_id=uid, refresh_hash=digest,
                                  generation=0, revoked_at=None, expires=True)
            return 1
        if 'SET REVOKED_AT' in upper:
            if 'SESSION_ID=?' in upper:
                sid, uid = params
                if sid in self.rows and self.rows[sid]['user_id'] == uid:
                    self.rows[sid]['revoked_at'] = True
            else:
                uid = params[0]
                for row in self.rows.values():
                    if row['user_id'] == uid:
                        row['revoked_at'] = True
            return 1
        if 'SET REFRESH_HASH' in upper:
            digest, gen, ttl, sid, uid = params
            row = self.rows[sid]
            assert row['user_id'] == uid and row['revoked_at'] is None
            row.update(refresh_hash=digest, generation=gen)
            return 1
        raise AssertionError('Unexpected SQL: ' + sql)

    def fetch_one(self, sql, params=()):
        self.sql.append(sql)
        if 'SELECT USER_ID, ROLE, ACCOUNT_STATUS, PASSWORD_HASH' in sql.upper():
            return dict(user_id=params[0], role='STUDENT', account_status='ACTIVE', password_hash='verified')
        sid, uid = params
        row = self.rows.get(sid)
        if not row or row['user_id'] != uid or row['revoked_at'] or not row['expires']:
            return None
        return row.copy()


class AuthenticationSessionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original_modules = {}
        for name in ('django', 'django.conf', 'database', 'database.connection',
                     'database.schema', 'phase27_tokens', 'phase27_sessions'):
            cls.original_modules[name] = sys.modules.get(name)
        cls.db = FakeSessionDB()
        settings = types.SimpleNamespace(JWT_SECRET='test-only-secret-not-for-deployment',
                                         JWT_ACCESS_MINUTES=30, JWT_REFRESH_DAYS=7)
        django = types.ModuleType('django')
        django_conf = types.ModuleType('django.conf')
        django_conf.settings = settings
        sys.modules['django'] = django
        sys.modules['django.conf'] = django_conf
        sys.modules['database'] = types.ModuleType('database')
        connection = types.ModuleType('database.connection')
        connection.execute = cls.db.execute
        connection.fetch_one = cls.db.fetch_one
        connection.oracle_transaction = cls.db.tx
        sys.modules['database.connection'] = connection
        schema = types.ModuleType('database.schema')
        schema.object_name = lambda name: 'EDUSPHERE_OWNER.' + name
        sys.modules['database.schema'] = schema
        spec = importlib.util.spec_from_file_location('phase27_tokens', ROOT/'accounts/tokens.py')
        tokens = importlib.util.module_from_spec(spec)
        sys.modules['phase27_tokens'] = tokens
        spec.loader.exec_module(tokens)
        cls.tokens = tokens
        spec = importlib.util.spec_from_file_location('phase27_fake.auth_sessions', ROOT/'accounts/auth_sessions.py')
        sessions = importlib.util.module_from_spec(spec)
        sessions.__package__ = 'phase27_fake'
        sys.modules['phase27_sessions'] = sessions
        # Load relative import .tokens via a fake package alias.
        fake_pkg = types.ModuleType('phase27_fake')
        fake_pkg.__path__ = []
        sys.modules['phase27_fake'] = fake_pkg
        sys.modules['phase27_fake.tokens'] = tokens
        fake_security=types.ModuleType('phase27_fake.shared_security')
        fake_security.mfa_claim_valid=lambda user,claims:True
        sys.modules['phase27_fake.shared_security']=fake_security
        spec.loader.exec_module(sessions)
        cls.sessions = sessions

    @classmethod
    def tearDownClass(cls):
        for name, original in cls.original_modules.items():
            if original is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = original
        sys.modules.pop('phase27_fake', None)
        sys.modules.pop('phase27_fake.tokens', None)
        sys.modules.pop('phase27_fake.shared_security', None)

    def setUp(self):
        self.db.rows.clear()
        self.db.sql.clear()
        self.db.commits = 0
        self.user = {'user_id': 17, 'username': 'learner', 'role': 'STUDENT', 'password_hash':'verified'}

    def test_new_session_tokens_are_unique_and_only_digests_are_persisted(self):
        first = self.sessions.start_session(self.user)
        second = self.sessions.start_session(self.user)
        self.assertNotEqual(first['refresh'], second['refresh'])
        self.assertNotEqual(first['access'], second['access'])
        self.assertEqual(len(self.db.rows), 2)
        for token in (first['refresh'], second['refresh']):
            self.assertNotIn(token, repr(self.db.rows))
            claim = self.tokens.decode_token(token, 'refresh')
            self.assertTrue(self.sessions.session_is_active(17, claim['sid']))
        self.assertEqual(self.db.commits, 2)

    def test_refresh_rotates_and_previous_token_replay_revokes_session(self):
        first = self.sessions.start_session(self.user)
        claims = self.tokens.decode_token(first['refresh'], 'refresh')
        updated = self.sessions.rotate_session(self.user, first['refresh'], claims)
        self.assertNotEqual(first['refresh'], updated['refresh'])
        self.assertEqual(self.tokens.decode_token(updated['refresh'], 'refresh')['gen'], 1)
        self.assertTrue(self.sessions.session_is_active(17, claims['sid']))
        with self.assertRaises(self.sessions.SessionRejected):
            self.sessions.rotate_session(self.user, first['refresh'], claims)
        self.assertFalse(self.sessions.session_is_active(17, claims['sid']))
        with self.assertRaises(self.sessions.SessionRejected):
            self.sessions.rotate_session(self.user, updated['refresh'],
                                         self.tokens.decode_token(updated['refresh'], 'refresh'))
        self.assertEqual(self.db.rollbacks, 0, 'Replay invalidation must commit')

    def test_revoke_one_session_does_not_revoke_another(self):
        one = self.sessions.start_session(self.user)
        two = self.sessions.start_session(self.user)
        a = self.tokens.decode_token(one['access'], 'access')['sid']
        b = self.tokens.decode_token(two['access'], 'access')['sid']
        self.sessions.revoke_session(17, a)
        self.assertFalse(self.sessions.session_is_active(17, a))
        self.assertTrue(self.sessions.session_is_active(17, b))
        self.sessions.revoke_all_sessions(17)
        self.assertFalse(self.sessions.session_is_active(17, b))

    def test_other_users_cannot_rotate_or_revoke_foreign_session(self):
        first = self.sessions.start_session(self.user)
        claims = self.tokens.decode_token(first['refresh'], 'refresh')
        with self.assertRaises(self.sessions.SessionRejected):
            self.sessions.rotate_session({'user_id': 18}, first['refresh'], claims)
        self.sessions.revoke_session(18, claims['sid'])
        self.assertTrue(self.sessions.session_is_active(17, claims['sid']))

    def test_legacy_tokens_and_invalid_identifiers_fail_closed(self):
        self.assertFalse(self.sessions.session_is_active(17, None))
        self.assertFalse(self.sessions.session_is_active(17, '../cross-user'))
        with self.assertRaises(self.sessions.SessionRejected):
            self.sessions.rotate_session(self.user, 'bad', {'sid': 'bad', 'sub': '17', 'gen': 0})
        for bad in (None, False, -1, 1000001, '0'):
            with self.subTest(bad=bad), self.assertRaises(self.sessions.SessionRejected):
                self.sessions.rotate_session(self.user, 'bad', {'sid': '00000000-0000-0000-0000-000000000000', 'sub': '17', 'gen': bad})

    def test_access_claims_reject_missing_sid_and_wrong_type(self):
        first = self.sessions.start_session(self.user)
        claims = self.tokens.decode_token(first['access'], 'access')
        self.assertIn('sid', claims)
        with self.assertRaises(Exception):
            self.tokens.decode_token(first['access'], 'refresh')
        with self.assertRaises(Exception):
            self.tokens.decode_token(first['refresh'], 'access')

    def test_sql_contract_uses_single_row_lock_and_hash_only(self):
        first = self.sessions.start_session(self.user)
        self.sessions.rotate_session(self.user, first['refresh'],
                                     self.tokens.decode_token(first['refresh'], 'refresh'))
        sql = '\n'.join(self.db.sql)
        self.assertIn('FOR UPDATE', sql)
        self.assertIn('REFRESH_HASH', sql)
        self.assertIn('REVOKED_AT', sql)
        self.assertNotIn(first['refresh'], sql)


class SourceWiringTests(unittest.TestCase):
    def test_auth_views_and_routes_enforce_session_lifecycle(self):
        src = (ROOT/'accounts/views.py').read_text('utf8')
        urls = (ROOT/'accounts/urls.py').read_text('utf8')
        authentication = (ROOT/'accounts/authentication.py').read_text('utf8')
        for snippet in ('start_session(', 'rotate_session(', 'revoke_session(', 'revoke_all_sessions('):
            self.assertIn(snippet, src)
        self.assertIn('session_is_active(', authentication)
        self.assertIn('logout-all/', urls)
        self.assertIn('logout/', urls)


if __name__ == '__main__':
    unittest.main(verbosity=2)
