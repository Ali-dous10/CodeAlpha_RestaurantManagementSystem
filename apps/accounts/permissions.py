"""Role-based permissions shared by every app.

Roles, from most to least powerful: admin > manager > staff > customer.
"""

from rest_framework.permissions import SAFE_METHODS, BasePermission


def _authenticated(request) -> bool:
    return bool(request.user and request.user.is_authenticated)


class IsManager(BasePermission):
    """Admins and managers only."""

    message = "Only managers can perform this action."

    def has_permission(self, request, view):
        return _authenticated(request) and request.user.is_manager


class IsStaffMember(BasePermission):
    """Staff, managers and admins (anyone who works at the restaurant)."""

    message = "Only restaurant staff can perform this action."

    def has_permission(self, request, view):
        return _authenticated(request) and request.user.is_staff_member


class ReadOnlyOrManager(BasePermission):
    """Anyone may read (even anonymous visitors); only managers may write."""

    message = "Only managers can modify this resource."

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        return _authenticated(request) and request.user.is_manager


class StaffReadManagerWrite(BasePermission):
    """Staff may read; only managers may write."""

    message = "Only managers can modify this resource."

    def has_permission(self, request, view):
        if not (_authenticated(request) and request.user.is_staff_member):
            return False
        return request.method in SAFE_METHODS or request.user.is_manager
