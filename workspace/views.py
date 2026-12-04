from django.shortcuts import render
from django.utils import timezone

from accounts.decorators import company_required
from accounts.models import User
from billing.fees import fee_status
from book import operations as book
from book.models import Operation
from money import cash
from money.models import CURRENCIES
from team.models import DebtRequest, LeaveRequest


@company_required
def home(request):
    """
    The first page after signing in.
    Managers see what is left to set up. Everyone sees their team.
    """
    company = request.user.company
    team = company.users.filter(is_active=True)

    context = {
        "company": company,
        "team": team,
        "announcements": company.announcements.select_related("posted_by")[:2],
        # For example ("in_progress", "In progress", 4)
        "operation_counts": [
            (value, label, company.operations.filter(status=value).count()) for value, label in Operation.STATUS_CHOICES
        ],
    }

    # Money figures are only for the people who handle money
    if request.user.role in (User.MANAGER, User.FINANCE_OFFICER):
        today = timezone.localdate()
        context["cash_now"] = {currency: cash.balance(company, currency, today) for currency in CURRENCIES}
        context["owed"] = book.owed_by_customers(company)

    if request.user.is_manager:
        open_invites = [invite for invite in company.invitations.filter(accepted_at=None, cancelled_at=None) if invite.is_open]

        # Count people in each role, for example ("Field officer", 3)
        role_counts = [(label, team.filter(role=value).count()) for value, label in User.ROLE_CHOICES]

        setup_steps = [
            {
                "title": "Complete your company details",
                "detail": "Registration number and contact email print on your reports.",
                "done": bool(company.registration_number and company.email),
                "url_name": "accounts:company",
            },
            {
                "title": "Add your company logo",
                "detail": "It appears in the side menu and on letterheads.",
                "done": bool(company.logo),
                "url_name": "accounts:company",
            },
            {
                "title": "Set up your charges",
                "detail": "Start from the standard Nimule charges, or list your own, in SSP or USD.",
                "done": company.charges.exists(),
                "url_name": "book:charges",
            },
            {
                "title": "Invite your field and finance officers",
                "detail": "Each person gets their own sign in and only sees what their role needs.",
                "done": team.count() > 1 or len(open_invites) > 0,
                "url_name": "accounts:staff",
            },
        ]

        # Requests from other staff that wait for a manager. A manager's own go to another manager.
        waiting_leave = LeaveRequest.objects.filter(company=company, status=LeaveRequest.PENDING).exclude(person=request.user).count()
        waiting_debts = DebtRequest.objects.filter(company=company, status=DebtRequest.PENDING).exclude(person=request.user).count()

        context.update({
            "waiting_leave": waiting_leave,
            "waiting_debts": waiting_debts,
            "fee": fee_status(company),
            "open_invites": open_invites,
            "role_counts": role_counts,
            "setup_steps": setup_steps,
            "steps_left": sum(1 for step in setup_steps if not step["done"]),
        })

    return render(request, "workspace/home.html", context)
