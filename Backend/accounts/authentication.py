import jwt

from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import AuthenticationFailed

from .principal import LMSPrincipal
from .oracle_identity import oracle_identity
from .repository import (
    get_user_by_id,
    get_student_id_by_user_id,
    get_instructor_id_by_user_id,
)
from .tokens import decode_token
from .auth_sessions import session_is_active


class LMSJWTAuthentication(BaseAuthentication):
    keyword = b"Bearer"

    def authenticate_header(self, request):
        # Makes DRF return 401 (with WWW-Authenticate) rather than 403
        # when credentials are missing/invalid on an authenticated endpoint.
        return "Bearer"

    def authenticate(self, request):
        header = get_authorization_header(request).split()

        if not header:
            return None

        if len(header) != 2 or header[0].lower() != self.keyword.lower():
            raise AuthenticationFailed("Use Authorization: Bearer <token>.")

        try:
            # Fail before JSON/JWT parsing on maliciously large bearer values.
            if len(header[1]) > 8192:
                raise AuthenticationFailed("Invalid or expired access token.")
            token = header[1].decode("utf-8")
            payload = decode_token(token, "access")
            user = get_user_by_id(int(payload["sub"]))
        except (jwt.InvalidTokenError, KeyError, ValueError):
            raise AuthenticationFailed("Invalid or expired access token.")
        except Exception:
            raise AuthenticationFailed("Unable to validate the access token.")

        if not user:
            raise AuthenticationFailed("User no longer exists.")

        if user["account_status"] != "ACTIVE":
            raise AuthenticationFailed("This account is not active.")
        # Revocation is checked on every access, not only on token refresh.
        # Missing Phase 27 session objects fail closed rather than bypassing checks.
        try:
            user_id = oracle_identity(user["user_id"])
            if user_id != int(payload['sub']) or not session_is_active(user_id, payload.get('sid')):
                raise AuthenticationFailed('Session expired or signed out.')
        except AuthenticationFailed:
            raise
        except Exception:
            raise AuthenticationFailed('Unable to validate this session.')

        student_id = None
        instructor_id = None

        try:
            if user["role"] == "STUDENT":
                student_id = oracle_identity(get_student_id_by_user_id(user_id))
            elif user["role"] == "INSTRUCTOR":
                instructor_id = oracle_identity(get_instructor_id_by_user_id(user_id))
            if (user['role'] not in ('STUDENT', 'INSTRUCTOR', 'ADMIN')
                    or (user['role'] == 'STUDENT' and student_id is None)
                    or (user['role'] == 'INSTRUCTOR' and instructor_id is None)):
                raise ValueError('Missing or invalid academic identity.')
        except ValueError:
            raise AuthenticationFailed("Invalid academic identity.") from None

        principal = LMSPrincipal(
            user_id=user_id,
            username=user["username"],
            email=user["email"],
            role=user["role"],
            account_status=user["account_status"],
            student_id=student_id,
            instructor_id=instructor_id,
        )

        return principal, payload
