from django.conf import settings
from rest_framework.views import APIView
from accounts.authentication import LMSJWTAuthentication
from accounts.permissions import IsAdmin
from academics.registration_views import reply
from academics.registration_repository import configured_policy
from academics.registration_extension_repository import require_enabled
from .phase65_transfer_repository import OracleSectionTransfer
from .phase65_transfer import transfer

class SectionTransferPreview(APIView):
    authentication_classes=[LMSJWTAuthentication]
    permission_classes=[IsAdmin]
    def post(self,request):
        require_enabled()
        return reply(transfer(request.user,request.data,OracleSectionTransfer(),configured_policy,settings.SECRET_KEY))

class SectionTransferCommit(SectionTransferPreview):
    def post(self,request):
        require_enabled()
        return reply(transfer(request.user,request.data,OracleSectionTransfer(),configured_policy,settings.SECRET_KEY,commit=True))
