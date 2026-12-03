"""
Small guards we put on top of views.

Think of them as the gate at the border post: before a page opens,
they check who you are and whether you are allowed through.
"""

from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect


def company_required(view):
    """You must be signed in and work for an approved company."""

    @wraps(view)
    @login_required
    def wrapper(request, *args, **kwargs):
        company = request.user.company

        # The platform admin has no company. Their place is /admin/.
        if company is None:
            return redirect("admin:index")

        if not company.is_approved:
            return redirect("accounts:waiting")

        return view(request, *args, **kwargs)

    return wrapper


def roles_required(*roles):
    """
    Only people with one of these roles may open the page. For example:

        @roles_required(User.MANAGER, User.FINANCE_OFFICER)
        def cash_book(request): ...
    """

    def decorator(view):
        @wraps(view)
        @company_required
        def wrapper(request, *args, **kwargs):
            if request.user.role not in roles:
                raise PermissionDenied
            return view(request, *args, **kwargs)

        return wrapper

    return decorator


def manager_required(view):
    """Only managers may open this page."""

    @wraps(view)
    @company_required
    def wrapper(request, *args, **kwargs):
        if not request.user.is_manager:
            raise PermissionDenied
        return view(request, *args, **kwargs)

    return wrapper
