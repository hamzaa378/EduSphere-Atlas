"""Portable Phase 27 token-input protection contract, no Django required."""
import unittest
from pathlib import Path

BACKEND=Path(__file__).resolve().parents[1]

class TokenResourceProtectionTests(unittest.TestCase):
    def test_bearer_header_limited_before_jwt_decode(self):
        source=(BACKEND/'accounts/authentication.py').read_text('utf8')
        before=source.index('if len(header[1]) > 8192:')
        after=source.index('payload = decode_token(token, "access")')
        self.assertLess(before, after)

    def test_refresh_serializer_limits_untrusted_raw_tokens(self):
        source=(BACKEND/'accounts/serializers.py').read_text('utf8')
        self.assertIn('refresh = serializers.CharField(max_length=8192', source)

    def test_generation_overflow_fails_closed(self):
        source=(BACKEND/'accounts/auth_sessions.py').read_text('utf8')
        self.assertIn('generation >= 1000000', source)
        self.assertIn('REVOKED_AT=SYSTIMESTAMP', source)
        self.assertIn('FOR UPDATE', source)

    def test_auth_events_do_not_return_oracle_details(self):
        source=(BACKEND/'accounts/views.py').read_text('utf8')
        self.assertIn('Invalid or expired refresh token.', source)
        self.assertNotIn('str(exc)', source)

if __name__ == '__main__':unittest.main()
