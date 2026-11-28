from rest_framework.views import APIView
from accounts.authentication import LMSJWTAuthentication
from accounts.permissions import IsInstructorOrAdmin
from academics.registration_views import reply
from .phase53_review import review
from .phase53_repository import OracleAttendanceReview


class AttendanceReviewView(APIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsInstructorOrAdmin]

    def get(self, request, offering_id):
        return reply(review(request.user, offering_id, OracleAttendanceReview()))
