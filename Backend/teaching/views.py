from django.http import HttpResponse
from accounts.permissions import IsInstructor,IsStudent,IsAdmin,IsAcademicPrincipal
from academic_suite.views import PrivateAcademicView
from core.responses import success_response
from core.exceptions import ValidationError
from learning.rc3a_delivery import export_template
from quiz.rc3b_views import export_questions
from insights.services import schedule
from . import productivity as p,exchange as x,library as lib
from django.conf import settings

def attachment(body,ctype,name):
    r=HttpResponse(body,content_type=ctype);r['Content-Disposition']=f'attachment; filename="{name}"';r['X-Content-Type-Options']='nosniff';r['Content-Security-Policy']="default-src 'none'; sandbox";return r

class InstructorOverview(PrivateAcademicView):
    permission_classes=[IsInstructor]
    def get(self,request):return success_response(data=p.overview(request.user,request.query_params.get('offering_id')))

class ArchivePreview(PrivateAcademicView):
    permission_classes=[IsInstructor]
    def get(self,request,offering_id):return success_response(data=p.archive_preview(request.user,offering_id))

class BulkSchedule(PrivateAcademicView):
    permission_classes=[IsInstructor]
    def post(self,request,offering_id):return success_response(data=p.bulk_schedule(request.user,offering_id,request.data))

class TeachingLibrary(PrivateAcademicView):
    permission_classes=[IsInstructor]
    def get(self,request,offering_id):return success_response(data=lib.list_items(request.user,offering_id))
    def post(self,request,offering_id):return success_response(data=lib.save(request.user,offering_id,request.data),status_code=201)

class LibrarySnapshot(PrivateAcademicView):
    permission_classes=[IsInstructor]
    def post(self,request,offering_id):
        data=request.data
        if not isinstance(data,dict) or set(data)!={'kind','title','revision'}:raise ValidationError('Exact snapshot selection required.')
        return success_response(data=lib.read(request.user,offering_id,data['kind'],data['title'],data['revision']))

class CourseSupport(PrivateAcademicView):
    permission_classes=[IsInstructor]
    def get(self,request,offering_id):return success_response(data=lib.support_list(request.user,offering_id))
    def put(self,request,offering_id):return success_response(data=lib.support_save(request.user,offering_id,request.data))

class AssistantOverview(PrivateAcademicView):
    permission_classes=[IsStudent]
    def get(self,request,offering_id):return success_response(data=lib.assistant_overview(request.user,offering_id))

class Calendar(PrivateAcademicView):
    permission_classes=[IsStudent | IsInstructor]
    def get(self,request):return attachment(x.calendar(schedule(request.user,request.query_params.get('offering_id'))),'text/calendar; charset=utf-8','atlas-calendar.ics')

class QtiExport(PrivateAcademicView):
    permission_classes=[IsInstructor]
    def post(self,request):
        p.teacher(request.user)
        data=export_questions(request.user,request.data)
        if len(data['questions'])!=1:raise ValidationError('QTI exchange accepts one question at a time.')
        return success_response(data={'xml':x.qti_export(data['questions'][0]),'private_answer_key':True})

class QtiPreview(PrivateAcademicView):
    permission_classes=[IsInstructor]
    def post(self,request):
        p.teacher(request.user)
        if not isinstance(request.data,dict) or set(request.data)!={'xml'}:raise ValidationError('Provide XML text only.')
        return success_response(data=x.qti_import(request.data['xml']))

class Cartridge(PrivateAcademicView):
    permission_classes=[IsInstructor]
    def get(self,request,offering_id):
        p.teacher(request.user);return attachment(x.cartridge(export_template(request.user,offering_id)),'application/octet-stream','atlas-course.imscc')

class TeachingCapabilities(PrivateAcademicView):
    permission_classes=[IsAcademicPrincipal]
    def get(self,request):
        return success_response(data={**p.branding(),'library_enabled':bool(getattr(settings,'RC3F_TEACHING_LIBRARY_ENABLED',False)), 'support_enabled':bool(getattr(settings,'RC3F_COURSE_SUPPORT_ENABLED',False)), 'integration_version':'1','sso_login_enabled':False})

class SsoReadiness(PrivateAcademicView):
    permission_classes=[IsAdmin]
    def get(self,request):return success_response(data=p.sso_readiness(request.user))


class CartridgePreview(PrivateAcademicView):
    permission_classes=[IsInstructor]
    def post(self,request):
        p.teacher(request.user)
        files=request.FILES.getlist('file')
        if len(files)!=1 or set(request.data)!={'file'} or len(request.data.getlist('file'))!=1 or files[0].size>1200000:raise ValidationError('Supply one cartridge ZIP of at most 1.2 MB.')
        return success_response(data=x.cartridge_preview(files[0].read(1200001)))
