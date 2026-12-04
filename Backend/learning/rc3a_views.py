from urllib.parse import quote
from django.http import HttpResponse
from accounts.permissions import IsStudent, IsInstructor, IsAdmin
from core.exceptions import ValidationError
from core.responses import success_response
from .views import PrivateLearningView
from . import rc3a_resources as resources


def one_file(request):
    files=request.FILES.getlist('file')
    if len(files)>1 or any(k!='file' for k in request.FILES):raise ValidationError('Supply one file only.')
    if hasattr(request.data,'getlist') and any(len(request.data.getlist(k))!=1 for k in request.data):
        raise ValidationError('Duplicate upload fields are not permitted.')
    return files[0] if files else None


class ResourceLibraryView(PrivateLearningView):
    def get(self,request,offering_id):
        return success_response(data=resources.listing(request.user,offering_id,request.query_params.get('after'),request.query_params.get('search','')))

    def post(self,request,offering_id):
        return success_response(data=resources.create(request.user,offering_id,request.data,one_file(request)),status_code=201)

    def get_permissions(self):
        if getattr(getattr(self,'request',None),'method',None)=='POST':return [IsInstructor()]
        return super().get_permissions()


class ResourceChangeView(PrivateLearningView):
    permission_classes=[IsInstructor]
    def post(self,request,offering_id,resource_id):
        return success_response(data=resources.change(request.user,offering_id,resource_id,request.data,one_file(request)))


class ResourceHistoryView(PrivateLearningView):
    permission_classes=[IsInstructor | IsAdmin]
    def get(self,request,offering_id,resource_id):
        return success_response(data=resources.history(request.user,offering_id,resource_id))


class ResourceDownloadView(PrivateLearningView):
    def get(self,request,offering_id,resource_id):
        name,body=resources.download(request.user,offering_id,resource_id,request.query_params.get('version'))
        response=HttpResponse(body,content_type='application/octet-stream')
        response['Content-Disposition']="attachment; filename*=UTF-8''"+quote(name,safe='')
        response['X-Content-Type-Options']='nosniff'
        response['Content-Security-Policy']="default-src 'none'; sandbox"
        return response

class TemplateExportView(PrivateLearningView):
    permission_classes=[IsInstructor]
    def get(self,request,offering_id):
        from .rc3a_delivery import export_template
        return success_response(data=export_template(request.user,offering_id))


class LearnerPreviewView(PrivateLearningView):
    permission_classes=[IsInstructor]
    def get(self,request,offering_id):
        from .rc3a_delivery import new_learner_preview
        return success_response(data=new_learner_preview(request.user,offering_id))
