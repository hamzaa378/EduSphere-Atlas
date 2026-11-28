from django.conf import settings
from rest_framework.views import APIView
from rest_framework.response import Response
from accounts.authentication import LMSJWTAuthentication
from accounts.permissions import IsAdmin
from .bulk_enrollment import process
from .registration_batch import PolicyEnrollmentBatch


class EnrollmentBatchPreviewView(APIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsAdmin]
    http_method_names = ['post', 'options']

    def post(self, request):
        result = process(request.user, request.data, PolicyEnrollmentBatch(), settings.SECRET_KEY)
        response = Response({'success': True, 'data': result})
        response['Cache-Control'] = 'no-store, private'
        return response


class EnrollmentBatchCommitView(EnrollmentBatchPreviewView):
    def post(self, request):
        result = process(request.user, request.data, PolicyEnrollmentBatch(), settings.SECRET_KEY, commit=True)
        response = Response({'success': True, 'data': result})
        response['Cache-Control'] = 'no-store, private'
        return response
