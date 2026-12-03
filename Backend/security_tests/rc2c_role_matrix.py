"""Inspect real DRF view permission checks without dispatching academic writes.
A route-level decision is not proof of object-level access; mixed-role routes
require separate service and live cross-account tests.
"""
from types import SimpleNamespace
from django.urls import get_resolver, URLResolver
from rest_framework.permissions import IsAuthenticated
from accounts.principal import LMSPrincipal

ROLES=('STUDENT','INSTRUCTOR','ADMIN','UNKNOWN')
PUBLIC={'api/health/','api/version/','api/auth/login/','api/auth/refresh/','api/auth/signup/','api/auth/public-programs/'}


def inventory():
    result=[]
    def walk(patterns,prefix=''):
        for item in patterns:
            route=prefix+str(item.pattern)
            if isinstance(item,URLResolver):walk(item.url_patterns,route);continue
            view=item.callback.cls
            for method in ('GET','POST','PUT','PATCH','DELETE'):
                if method.lower() not in view.http_method_names or not callable(getattr(view,method.lower(),None)):continue
                allowed=[]
                for role in (None,)+ROLES:
                    user=None if role is None else LMSPrincipal(1,'fixture','fixture@example.invalid',role,'ACTIVE',2 if role=='STUDENT' else None,3 if role=='INSTRUCTOR' else None)
                    request=SimpleNamespace(user=user,method=method)
                    instance=view();instance.request=request
                    if all(p.has_permission(request,instance) for p in instance.get_permissions()):allowed.append(role or 'ANONYMOUS')
                result.append({'route':route,'method':method,'view':view.__name__,'allowed':allowed})
    walk(get_resolver().url_patterns)
    return sorted(result,key=lambda x:(x['route'],x['method']))
