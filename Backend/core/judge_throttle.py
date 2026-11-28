"""Authenticated judge endpoints are bounded even if browser buttons are bypassed.

DRF's built-in user throttle expects Django User.pk; EduSphere uses an
LMSPrincipal with user_id. Use the principal ID explicitly, not a supplied
client field. For multiple Django processes, configure one shared Django cache
(e.g. Redis) before relying on these limits globally.
"""
from rest_framework.throttling import SimpleRateThrottle


class PrincipalJudgeThrottle(SimpleRateThrottle):
    scope = 'judge_exec'

    def get_cache_key(self, request, view):
        user_id = getattr(request.user, 'user_id', None)
        if user_id is None:
            return None  # IsAuthenticated is the authoritative access gate.
        return self.cache_format % {'scope': self.scope, 'ident': f'lms:{int(user_id)}'}


class PrincipalPreflightThrottle(PrincipalJudgeThrottle):
    scope = 'judge_preflight'
