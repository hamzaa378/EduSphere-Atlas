from rest_framework.permissions import BasePermission, IsAuthenticated
from .principal_policy import valid_principal


class HasRole(BasePermission):
    allowed_roles = set()

    def has_permission(self, request, view):
        user = getattr(request, "user", None)
        return valid_principal(user, self.allowed_roles)


class IsStudent(HasRole):
    allowed_roles = {"STUDENT"}


class IsInstructor(HasRole):
    allowed_roles = {"INSTRUCTOR"}


class IsAdmin(HasRole):
    allowed_roles = {"ADMIN"}


class IsInstructorOrAdmin(HasRole):
    allowed_roles = {"INSTRUCTOR", "ADMIN"}


class IsAcademicPrincipal(IsAuthenticated):
    def has_permission(self,request,view):
        return valid_principal(getattr(request, 'user', None))
