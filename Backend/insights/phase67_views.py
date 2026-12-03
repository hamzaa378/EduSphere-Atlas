from rest_framework.views import APIView
from accounts.permissions import IsAcademicPrincipal
from accounts.authentication import LMSJWTAuthentication
from academics.registration_views import reply
from .phase67_repository import enabled,require_enabled,OracleBookmarks
from .phase67_bookmarks import change
class BookmarkCapability(APIView):
    authentication_classes=[LMSJWTAuthentication];permission_classes=[IsAcademicPrincipal]
    def get(self,request):return reply({'enabled':enabled()})
class Bookmark(BookmarkCapability):
    def put(self,request,material_id):
        require_enabled();return reply(change(request.user,material_id,request.data,OracleBookmarks()))
