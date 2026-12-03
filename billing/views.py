from django.conf import settings
from django.shortcuts import render

from accounts.decorators import manager_required

from .fees import fee_status, how_to_pay


@manager_required
def monthly_fee(request):
    """Managers see what the fee is, when it is due, how to pay, and every receipt."""
    company = request.user.company
    return render(request, "billing/monthly_fee.html", {
        "company": company,
        "fee": fee_status(company),
        "payments": company.payments.all(),
        "monthly_fee": settings.MONTHLY_FEE_USD,
        "how_to_pay": how_to_pay(),
    })
