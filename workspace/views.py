from django.shortcuts import render

from accounts.decorators import company_required
from accounts.models import User
from billing.fees import fee_status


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
    }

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
                "title": "Invite your field and finance officers",
                "detail": "Each person gets their own sign in and only sees what their role needs.",
                "done": team.count() > 1 or len(open_invites) > 0,
                "url_name": "accounts:staff",
            },
        ]

        context.update({
            "fee": fee_status(company),
            "open_invites": open_invites,
            "role_counts": role_counts,
            "setup_steps": setup_steps,
            "steps_left": sum(1 for step in setup_steps if not step["done"]),
        })

    return render(request, "workspace/home.html", context)
