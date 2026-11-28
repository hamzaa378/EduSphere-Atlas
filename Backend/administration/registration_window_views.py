from rest_framework.views import APIView
from rest_framework.response import Response
from accounts.authentication import LMSJWTAuthentication
from accounts.permissions import IsAdmin
from .registration_window import read, update
from .registration_window_repository import OracleRegistrationWindow


class RegistrationWindowView(APIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsAdmin]
    http_method_names = ['get', 'put', 'head', 'options']

    def get(self, request, semester_id):
        return self.reply(read(request.user, semester_id, OracleRegistrationWindow()))

    def put(self, request, semester_id):
        return self.reply(update(request.user, semester_id, request.data, OracleRegistrationWindow()))

    @staticmethod
    def reply(result):
        response = Response({'success': True, 'data': result})
        response['Cache-Control'] = 'no-store, private'
        return response
