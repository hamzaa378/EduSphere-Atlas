"""Phase 26: deny storage of authenticated academic API responses by default.

This is deliberately placed at the middleware boundary, not in individual
views. It covers JSON, CSV exports, authentication failures, and exceptional
responses, even if a new APIView forgets its own no-store headers.
"""
from django.utils.cache import patch_vary_headers


class PrivateAPIResponseMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.path_info.startswith('/api/'):
            response['Cache-Control'] = 'private, no-store, max-age=0, must-revalidate'
            response['Pragma'] = 'no-cache'
            response['Expires'] = '0'
            response['Referrer-Policy'] = 'no-referrer'
            response['X-Content-Type-Options'] = 'nosniff'
            # An intermediary must never reuse an authenticated response for
            # a different student or instructor, even if caching is mis-set.
            patch_vary_headers(response, ('Authorization', 'Cookie'))
        return response
