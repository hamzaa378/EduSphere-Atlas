"""Opt-in same-host TLS termination boundary, not a general proxy trust policy."""
from ipaddress import ip_address
from django.http import JsonResponse
from django.conf import settings


def trusted_client(request):
    if not getattr(settings,'PRODUCTION_TLS_REQUIRED',False):return None
    try:
        peer=ip_address(request.META.get('REMOTE_ADDR',''))
        if peer not in (ip_address('127.0.0.1'),ip_address('::1')):return None
        if request.META.get('HTTP_X_FORWARDED_PROTO')!='https':return None
        return str(ip_address(request.META.get('HTTP_X_ATLAS_CLIENT_IP','')))
    except ValueError:return None


class ProductionIngressMiddleware:
    def __init__(self,get_response):self.get_response=get_response
    def __call__(self,request):
        client=trusted_client(request)
        if client is None:
            response=JsonResponse({'detail':'Trusted HTTPS ingress required.'},status=403)
            response['Cache-Control']='no-store';return response
        return self.get_response(request)
