"""Authenticated judge endpoints are bounded even if browser buttons are bypassed.

DRF's built-in user throttle expects Django User.pk; EduSphere uses an
LMSPrincipal with user_id. Use the principal ID explicitly, not a supplied
client field. For multiple Django processes, configure one shared Django cache
(e.g. Redis) before relying on these limits globally.
"""
from rest_framework.throttling import SimpleRateThrottle


class PrincipalJudgeThrottle(SimpleRateThrottle):
    scope = 'judge_exec'

    def allow_request(self, request, view):
        from core.judge_capacity import shared_rate, CapacityUnavailable
        from rest_framework.exceptions import APIException
        user_id = getattr(request.user, 'user_id', None)
        if user_id is None or self.rate is None:
            return super().allow_request(request, view)
        try:
            admitted = shared_rate(self.scope, int(user_id), self.num_requests, self.duration)
        except CapacityUnavailable:
            class SharedAdmissionUnavailable(APIException):
                status_code = 503
                default_detail = 'Shared judge admission unavailable.'
            raise SharedAdmissionUnavailable()
        if admitted is None:
            return super().allow_request(request, view)
        return admitted

    def wait(self):
        # Shared rolling-window rejection has no per-worker history.
        if not hasattr(self, 'history'):
            return self.duration
        return super().wait()

    def get_cache_key(self, request, view):
        user_id = getattr(request.user, 'user_id', None)
        if user_id is None:
            return None  # IsAuthenticated is the authoritative access gate.
        return self.cache_format % {'scope': self.scope, 'ident': f'lms:{int(user_id)}'}


class PrincipalPreflightThrottle(PrincipalJudgeThrottle):
    scope = 'judge_preflight'
