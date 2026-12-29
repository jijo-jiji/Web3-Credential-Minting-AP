"""Who may call each endpoint.

REQ_NF04: every request is checked for the user's role and company, so a user reaches only
the functions of their role and only their own company's data.
"""

from rest_framework.permissions import BasePermission

from .models import UserProfile


def profile_of(user) -> UserProfile | None:
    """The user's company and role, or None if they have none or aren't logged in."""
    if not user.is_authenticated:
        return None
    # A user without a profile, such as a superuser made with createsuperuser, has no company.
    return getattr(user, "profile", None)


class BelongsToCompany(BasePermission):
    """The user belongs to a company and has a role there."""

    message = "Your account is not linked to a company yet. Ask your company admin to add you."

    def has_permission(self, request, view) -> bool:
        return profile_of(request.user) is not None


class IsOperator(BasePermission):
    """Operators only. The SRS gives /api/v1/dashboard/ to the Operator role (UC022)."""

    message = "Only operators can open the dashboard."

    def has_permission(self, request, view) -> bool:
        profile = profile_of(request.user)
        return profile is not None and profile.role == UserProfile.Role.OPERATOR


class CanImportRecords(IsOperator):
    """Operators only. The SRS gives record import (UC004) to the Operator role."""

    message = "Only operators can import records."
