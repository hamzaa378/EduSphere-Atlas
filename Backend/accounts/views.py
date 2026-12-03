import jwt

from django.contrib.auth.hashers import check_password
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView
from .admission import PublicAuthThrottle, address
from .shared_security import verify_mfa
from core.security_events import security_event
from django.contrib.auth.hashers import make_password
from functools import lru_cache

@lru_cache(maxsize=1)
def _dummy_hash():
    return make_password("edusphere-invalid-account-timing-placeholder")
from .registration import register_student, public_programs

from .repository import (
    get_user_by_username,
    get_user_by_id,
    update_last_login,
    log_activity,
)
from .serializers import LoginSerializer, RefreshSerializer
from .tokens import decode_token
from .auth_sessions import (
    SessionRejected, start_session, rotate_session,
    revoke_session, revoke_all_sessions,
)


def _client_ip(request):
    # Do not trust client-supplied X-Forwarded-For without a configured,
    # trusted reverse proxy. REMOTE_ADDR avoids spoofed audit identities.
    return address(request)


def _public_user(user):
    return {
        "user_id": int(user["user_id"]),
        "username": user["username"],
        "email": user["email"],
        "phone": user["phone"],
        "role": user["role"],
        "account_status": user["account_status"],
        "last_login": user["last_login"],
    }


class LoginThrottle(PublicAuthThrottle):
    scope='login';ip_limit=10;window=60;global_limit=600


class RefreshThrottle(PublicAuthThrottle):
    scope='refresh';ip_limit=30;window=60;global_limit=1800


class LoginView(APIView):
    authentication_classes = []
    permission_classes = []
    throttle_classes = [LoginThrottle]

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user = get_user_by_username(serializer.validated_data["username"])

        # Keep the same response for missing user and wrong password.
        password_ok = check_password(serializer.validated_data["password"], user["password_hash"] if user else _dummy_hash())
        if not user or not password_ok:
            security_event('auth_rejected')
            return Response(
                {"detail": "Invalid username or password."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        if user["account_status"] != "ACTIVE":
            return Response(
                {"detail": "This account is not active."},
                status=status.HTTP_403_FORBIDDEN,
            )

        try:
            mfa=verify_mfa(user,serializer.validated_data.get('otp'))
        except ValueError:
            security_event('mfa_rejected')
            return Response({"detail":"Administrator verification failed."},status=status.HTTP_401_UNAUTHORIZED)
        update_last_login(int(user["user_id"]))
        refreshed_user = get_user_by_id(int(user["user_id"]))
        # Account status may have changed after password verification.
        if not refreshed_user or refreshed_user['account_status'] != 'ACTIVE':
            return Response({"detail": "This account is not active."}, status=status.HTTP_403_FORBIDDEN)
        if refreshed_user["password_hash"] != user["password_hash"] or refreshed_user["role"] != user["role"]:
            return Response({"detail": "Invalid username or password."}, status=status.HTTP_401_UNAUTHORIZED)

        try:
            log_activity(
                int(user["user_id"]),
                "LOGIN",
                "User authenticated through Django API.",
                _client_ip(request),
            )
        except Exception:
            # Login should not fail only because non-critical activity logging
            # could not be written.
            pass

        # Persist the session before issuing tokens; never return stateless tokens.
        try:
            tokens=start_session(refreshed_user,mfa=mfa)
        except SessionRejected:
            return Response({"detail":"Account changed. Sign in again."},status=status.HTTP_401_UNAUTHORIZED)
        return Response({**tokens, "user": _public_user(refreshed_user)})


class RefreshView(APIView):
    authentication_classes = []
    permission_classes = []
    throttle_classes = [RefreshThrottle]

    def post(self, request):
        serializer = RefreshSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            payload = decode_token(
                serializer.validated_data["refresh"],
                "refresh",
            )
            user = get_user_by_id(int(payload["sub"]))
        except (jwt.InvalidTokenError, KeyError, ValueError):
            return Response(
                {"detail": "Invalid or expired refresh token."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        if not user or user["account_status"] != "ACTIVE":
            return Response(
                {"detail": "User account is not active."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        try:
            return Response(rotate_session(user, serializer.validated_data['refresh'], payload))
        except SessionRejected:
            security_event('refresh_rejected')
            return Response(
                {"detail": "Invalid or expired refresh token."},
                status=status.HTTP_401_UNAUTHORIZED,
            )


class MeView(APIView):
    def get(self, request):
        user = get_user_by_id(request.user.user_id)
        return Response(_public_user(user))


class SignupThrottle(PublicAuthThrottle):
    scope='signup';ip_limit=5;window=3600;global_limit=300


class PublicProgramListView(APIView):
    authentication_classes = []
    permission_classes = []
    def get(self, request):
        return Response({'success':True,'data':public_programs()})


class StudentSignupView(APIView):
    authentication_classes = []
    permission_classes = []
    throttle_classes = [SignupThrottle]
    def post(self, request):
        result=register_student(request.data)
        return Response({'success':True,'data':result},status=status.HTTP_202_ACCEPTED)


class LogoutView(APIView):
    """Revoke the current session, then the client discards local credentials."""
    def post(self, request):
        revoke_session(request.user.user_id, request.auth.get('sid'))
        return Response(status=status.HTTP_204_NO_CONTENT)


class LogoutAllView(APIView):
    """User-initiated account-wide logout across browser sessions."""
    def post(self, request):
        revoke_all_sessions(request.user.user_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class SessionsView(APIView):
    def get(self,request):
        from .auth_sessions import list_sessions
        return Response(list_sessions(request.user.user_id,request.auth['sid']))


class SessionRevokeView(APIView):
    def post(self,request,sid):
        # Scope the update to the authenticated user; never accept a user ID.
        revoke_session(request.user.user_id,str(sid))
        security_event('session_revoked')
        return Response(status=status.HTTP_204_NO_CONTENT)


from .permissions import IsAdmin
class SecuritySummaryView(APIView):
    permission_classes=[IsAdmin]
    def get(self,request):
        from core.security_events import security_summary
        return Response(security_summary())
