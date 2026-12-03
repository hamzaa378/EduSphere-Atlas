from rest_framework.permissions import BasePermission, IsAuthenticated


class HasRole(BasePermission):
    allowed_roles = set()

    def has_permission(self, request, view):
        user = getattr(request, "user", None)
        return bool(
            user
            and getattr(user, "is_authenticated", False)
            and getattr(user, "role", None) in self.allowed_roles
        )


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
        return super().has_permission(request,view) and getattr(request.user,'role',None) in ('STUDENT','INSTRUCTOR','ADMIN')
