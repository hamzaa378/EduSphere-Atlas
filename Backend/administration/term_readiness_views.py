from rest_framework.views import APIView
from rest_framework.response import Response
from accounts.authentication import LMSJWTAuthentication
from accounts.permissions import IsAdmin
from .term_readiness import term_readiness
from .term_readiness_repository import readiness_rows


class AdminTermReadinessView(APIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsAdmin]
    http_method_names = ['get', 'head', 'options']

    def get(self, request, semester_id):
        response = Response({'success': True, 'data': term_readiness(request.user, semester_id, readiness_rows)})
        response['Cache-Control'] = 'no-store, private'
        return response
