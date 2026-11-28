"""No writes, no database credentials, admin role strictly required."""
from rest_framework.views import APIView
from rest_framework.response import Response
from accounts.authentication import LMSJWTAuthentication
from accounts.permissions import IsAdmin
from .operations import snapshot

class AdminOperationsView(APIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsAdmin]

    def get(self, request):
        response = Response({'success': True, 'data': snapshot()})
        response['Cache-Control'] = 'no-store, private'
        return response
