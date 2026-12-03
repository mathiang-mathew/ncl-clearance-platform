"""
Pages for the agency's money.

Managers and finance officers keep the cash book and the bank accounts.
"""

from datetime import date, timedelta

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.decorators import manager_required, roles_required
from accounts.models import User

from . import cash
from .forms import CashEntryForm, CloseDayForm
from .models import CashEntry

finance_required = roles_required(User.MANAGER, User.FINANCE_OFFICER)


def day_from(request):
    """The day in the address, like ?day=2026-12-03. Today if it is missing or wrong."""
    today = timezone.localdate()
    try:
        day = date.fromisoformat(request.GET.get("day", ""))
    except ValueError:
        return today
    return min(day, today)


def cash_book_url(day):
    return f"{reverse('money:cash_book')}?day={day.isoformat()}"


# ---------- Cash book ----------

@finance_required
def cash_book(request):
    company = request.user.company
    day = day_from(request)
    entry_form = CashEntryForm()
    close_form = CloseDayForm()

    if request.method == "POST":
        if not cash.can_record_on(company, day):
            messages.error(request, "This day is closed, so it cannot change.")
            return redirect(cash_book_url(day))

        if request.POST.get("action") == "close":
            close_form = CloseDayForm(request.POST)
            if close_form.is_valid():
                cash.close_day(
                    company,
                    day,
                    close_form.cleaned_data["counted_ssp"],
                    close_form.cleaned_data["counted_usd"],
                    request.user,
                    close_form.cleaned_data["note"],
                )
                messages.success(request, f"{day:%d %B} is closed. Its entries are now locked.")
                return redirect(cash_book_url(day))
        else:
            entry_form = CashEntryForm(request.POST)
            if entry_form.is_valid():
                entry = entry_form.save(commit=False)
                entry.company = company
                entry.day = day
                entry.recorded_by = request.user
                entry.save()
                messages.success(request, "Added to the cash book.")
                return redirect(cash_book_url(day))

    closing = company.cash_closings.filter(day=day).first()
    latest = cash.last_closing(company)
    today = timezone.localdate()

    return render(request, "money/cash_book.html", {
        "day": day,
        "is_today": day == today,
        "previous_day": day - timedelta(days=1),
        "next_day": day + timedelta(days=1) if day < today else None,
        "entries": company.cash_entries.filter(day=day).select_related("recorded_by"),
        "summary": cash.day_summary(company, day),
        "can_record": cash.can_record_on(company, day),
        "closing": closing,
        "can_reopen": closing is not None and closing == latest and request.user.is_manager,
        "entry_form": entry_form,
        "close_form": close_form,
    })


@require_POST
@finance_required
def delete_cash_entry(request, pk):
    entry = get_object_or_404(CashEntry, pk=pk, company=request.user.company)
    if entry.is_automatic or not cash.can_record_on(request.user.company, entry.day):
        raise PermissionDenied
    if not (request.user.is_manager or entry.recorded_by == request.user):
        raise PermissionDenied
    entry.delete()
    messages.success(request, "Entry removed.")
    return redirect(cash_book_url(entry.day))


@require_POST
@manager_required
def reopen_day(request, day):
    company = request.user.company
    try:
        day = date.fromisoformat(day)
    except ValueError:
        raise Http404
    closing = get_object_or_404(company.cash_closings, day=day)
    if closing != cash.last_closing(company):
        # Days are reopened from the latest one backwards
        raise PermissionDenied
    cash.reopen_day(closing)
    messages.success(request, f"{closing.day:%d %B} is open again. Count the cash and close it when it is right.")
    return redirect(cash_book_url(closing.day))
