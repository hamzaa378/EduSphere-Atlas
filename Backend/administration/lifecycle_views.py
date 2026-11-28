from django.conf import settings
from rest_framework.views import APIView
from accounts.authentication import LMSJWTAuthentication
from accounts.permissions import IsAdmin,IsStudent
from academics.registration_views import reply
from academics.registration_extension import policy_admin,student_queue,admin_queue,admin_remove
from academics.registration_extension_repository import OracleRegistrationExtension,require_enabled
from academics.registration_repository import configured_policy
from core.exceptions import ValidationError
from .lifecycle import rollover
from .lifecycle_repository import OracleRollover

class AdminBase(APIView):
    authentication_classes=[LMSJWTAuthentication]
    permission_classes=[IsAdmin]

class RolloverPreviewView(AdminBase):
    def post(self,request):return reply(rollover(request.user,request.data,OracleRollover(),settings.SECRET_KEY))
class RolloverCommitView(AdminBase):
    def post(self,request):return reply(rollover(request.user,request.data,OracleRollover(),settings.SECRET_KEY,commit=True))
class PersistentPolicyView(AdminBase):
    def get(self,request,semester_id):
        require_enabled();return reply(policy_admin(request.user,semester_id,OracleRegistrationExtension()))
    def put(self,request,semester_id):
        require_enabled()
        if not isinstance(request.data,dict):raise ValidationError('Policy object required.')
        return reply(policy_admin(request.user,semester_id,OracleRegistrationExtension(),request.data))
class AdminQueueView(AdminBase):
    def get(self,request,offering_id):
        require_enabled();return reply(admin_queue(request.user,offering_id,OracleRegistrationExtension(),policy=configured_policy))
    def post(self,request,offering_id):
        require_enabled()
        if not isinstance(request.data,dict):raise ValidationError('Promotion object required.')
        return reply(admin_queue(request.user,offering_id,OracleRegistrationExtension(),request.data,configured_policy))
    def delete(self,request,offering_id):
        require_enabled();return reply(admin_remove(request.user,offering_id,OracleRegistrationExtension(),request.data))
class StudentQueueView(APIView):
    authentication_classes=[LMSJWTAuthentication]
    permission_classes=[IsStudent]
    def get(self,request,offering_id):
        require_enabled();return reply(student_queue(request.user,offering_id,OracleRegistrationExtension(),configured_policy))
    def post(self,request,offering_id):
        require_enabled()
        if request.data!={'confirm':True} or request.data.get('confirm') is not True:raise ValidationError('Explicit confirmation required.')
        return reply(student_queue(request.user,offering_id,OracleRegistrationExtension(),configured_policy,'join'))
    def delete(self,request,offering_id):
        require_enabled();return reply(student_queue(request.user,offering_id,OracleRegistrationExtension(),configured_policy,'cancel'))

from academics.registration_bundle import bundle
class BundlePreviewView(APIView):
    authentication_classes=[LMSJWTAuthentication]
    permission_classes=[IsStudent]
    def post(self,request):return reply(bundle(request.user,request.data,OracleRegistrationExtension(),configured_policy,settings.SECRET_KEY))
class BundleCommitView(BundlePreviewView):
    def post(self,request):return reply(bundle(request.user,request.data,OracleRegistrationExtension(),configured_policy,settings.SECRET_KEY,commit=True))

class AdminQueueAllocationView(AdminBase):
    def post(self,request,offering_id):
        from .phase43_queue import allocate
        require_enabled()
        return reply(allocate(request.user,offering_id,request.data,OracleRegistrationExtension(),configured_policy))
