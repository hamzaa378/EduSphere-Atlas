from rest_framework.views import APIView
from rest_framework.response import Response
from accounts.authentication import LMSJWTAuthentication
from accounts.permissions import IsAdmin
from .phase56_portfolio import portfolio
from .phase56_repository import rows_for_term

class AdminSemesterPortfolioView(APIView):
    authentication_classes=[LMSJWTAuthentication]
    permission_classes=[IsAdmin]
    http_method_names=['get','head','options']
    def get(self,request,semester_id):
        response=Response({'success':True,'data':portfolio(request.user,semester_id,rows_for_term)})
        response['Cache-Control']='no-store, private'
        return response

class AdminReportStudentsView(APIView):
    authentication_classes=[LMSJWTAuthentication]
    permission_classes=[IsAdmin]
    http_method_names=['get','head','options']
    def get(self,request):
        from .phase56_repository import report_students
        response=Response({'success':True,'data':report_students()})
        response['Cache-Control']='no-store, private'
        return response

class AdminReportStudentsPagedView(APIView):
    authentication_classes=[LMSJWTAuthentication]
    permission_classes=[IsAdmin]
    http_method_names=['get','head','options']
    def get(self,request):
        from insights.phase64_productivity import student_directory
        response=Response({'success':True,'data':student_directory(request.user,request.query_params.get('search',''),request.query_params.get('after_id'))})
        response['Cache-Control']='no-store, private'
        return response
