"""Authenticated administrator-only read-only semester planning endpoint."""
from rest_framework.views import APIView
from rest_framework.response import Response
from accounts.authentication import LMSJWTAuthentication
from accounts.permissions import IsAdmin
from core.exceptions import ValidationError
from .semester_planner import snapshot


class AdminSemesterPlannerView(APIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsAdmin]
    http_method_names = ['get', 'head', 'options']

    def get(self, request):
        source = request.query_params.get('source_semester_id')
        target = request.query_params.get('target_semester_id')
        try:
            data = snapshot(source, target)
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc
        response = Response({'success': True, 'data': data})
        response['Cache-Control'] = 'no-store, private'
        return response
