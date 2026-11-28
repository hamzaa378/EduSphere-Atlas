"""Administrator-only read-only clash snapshot and what-if simulation."""
from rest_framework.views import APIView
from accounts.authentication import LMSJWTAuthentication
from accounts.permissions import IsAdmin
from academics.registration_views import reply
from database.query import fetch_one,fetch_all
from database.schema import object_name as t
from core.exceptions import NotFoundError
from .phase61_clashes import preview, MAX_ROWS


def rows(term):
    if not fetch_one(f'SELECT SEMESTER_ID FROM {t("SEMESTER")} WHERE SEMESTER_ID=?',(term,)):raise NotFoundError('Semester not found.')
    return fetch_all(f'''SELECT o.OFFERING_ID,o.SEMESTER_ID,o.OFFERING_STATUS,c.COURSE_CODE,o.SECTION_CODE,o.SLOT_DAY,o.START_TIME,o.END_TIME,e.STUDENT_ID
        FROM {t('COURSE_OFFERING')} o JOIN {t('COURSE')} c ON c.COURSE_ID=o.COURSE_ID
        LEFT JOIN {t('ENROLLMENT')} e ON e.OFFERING_ID=o.OFFERING_ID AND e.ENROLLMENT_STATUS='ENROLLED'
        WHERE o.SEMESTER_ID=? AND o.OFFERING_STATUS IN ('OPEN','PLANNED')
        ORDER BY o.OFFERING_ID,e.STUDENT_ID FETCH FIRST {MAX_ROWS+1} ROWS ONLY''',(term,))

class AdminStudentClashPreview(APIView):
    authentication_classes=[LMSJWTAuthentication]
    permission_classes=[IsAdmin]
    def post(self,request,semester_id):return reply(preview(request.user,semester_id,request.data,rows))
