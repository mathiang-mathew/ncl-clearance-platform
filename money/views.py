"""
Pages for the agency's money.

Managers and finance officers keep the cash book and the bank accounts.
"""

from datetime import date, timedelta

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.decorators import company_required, manager_required, roles_required
from accounts.models import User

from . import bank, cash, field
from .forms import BankAccountForm, BankEntryForm, CashEntryForm, CloseDayForm, FieldEntryForm, SpentForm
from .models import BankAccount, BankEntry, CashEntry, FieldEntry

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


# ---------- Bank accounts ----------

@finance_required
def bank_accounts(request):
    company = request.user.company
    form = BankAccountForm()

    if request.method == "POST":
        # Only managers add bank accounts
        if not request.user.is_manager:
            raise PermissionDenied
        form = BankAccountForm(request.POST)
        if form.is_valid():
            account = form.save(commit=False)
            account.company = company
            account.save()
            messages.success(request, f"{account} added.")
            return redirect("money:bank_account", pk=account.pk)

    accounts = list(company.bank_accounts.all())
    for account in accounts:
        account.current_balance = account.balance()

    return render(request, "money/bank_accounts.html", {"accounts": accounts, "form": form})


@finance_required
def bank_account(request, pk):
    company = request.user.company
    account = get_object_or_404(BankAccount, pk=pk, company=company)
    form = BankEntryForm(initial={"day": timezone.localdate()})
    details_form = BankAccountForm(instance=account)

    if request.method == "POST":
        action = request.POST.get("action")

        if action in ("details", "switch") and not request.user.is_manager:
            raise PermissionDenied

        if action == "switch":
            account.is_active = not account.is_active
            account.save()
            messages.success(request, f"{account} is switched {'back on' if account.is_active else 'off'}.")
            return redirect("money:bank_account", pk=account.pk)

        if action == "details":
            details_form = BankAccountForm(request.POST, instance=account)
            if details_form.is_valid():
                details_form.save()
                messages.success(request, "Account details saved.")
                return redirect("money:bank_account", pk=account.pk)

        else:
            form = BankEntryForm(request.POST)
            if form.is_valid():
                entry = form.save(commit=False)
                entry.account = account
                with_cash = form.cleaned_data["with_cash"]
                if with_cash and not cash.can_record_on(company, entry.day):
                    form.add_error("with_cash", "The cash book for that day is closed. Pick a later day, or untick this.")
                else:
                    bank.record(entry, with_cash, request.user)
                    note = " The cash book is updated too." if with_cash else ""
                    messages.success(request, f"{entry.get_direction_display()} recorded.{note}")
                    return redirect("money:bank_account", pk=account.pk)

    entries = account.entries.select_related("recorded_by", "cash_entry")
    return render(request, "money/bank_account.html", {
        "account": account,
        "balance": account.balance(),
        "page": Paginator(entries, 50).get_page(request.GET.get("page")),
        "form": form,
        "details_form": details_form,
    })


@require_POST
@finance_required
def delete_bank_entry(request, pk):
    company = request.user.company
    entry = get_object_or_404(BankEntry, pk=pk, account__company=company)
    if not (request.user.is_manager or entry.recorded_by == request.user):
        raise PermissionDenied

    if hasattr(entry, "truck_payment"):
        messages.error(request, "This is a customer's payment for a truck. Remove it from that truck's page in the Business Book.")
    elif entry.cash_entry and not cash.can_record_on(company, entry.cash_entry.day):
        messages.error(request, "This moved office cash on a day that is now closed, so it cannot be removed.")
    else:
        bank.remove(entry)
        messages.success(request, "Entry removed.")
    return redirect("money:bank_account", pk=entry.account.pk)


# ---------- Field ledger ----------

def handles_money(user):
    return user.role in (User.MANAGER, User.FINANCE_OFFICER)


@company_required
def field_ledger(request):
    """
    Field officers see what they are holding and record what they spend.
    Managers and finance officers see every officer, give money and take it back.
    """
    company = request.user.company
    office = handles_money(request.user)
    today = timezone.localdate()

    if office:
        form = FieldEntryForm(company=company, initial={"day": today})
    else:
        form = SpentForm(company=company, initial={"day": today})

    if request.method == "POST":
        form = FieldEntryForm(request.POST, company=company) if office else SpentForm(request.POST, company=company)
        if form.is_valid():
            entry = form.save(commit=False)
            entry.company = company
            if not office:
                entry.officer = request.user
                entry.kind = FieldEntry.SPENT

            passes_cash_box = entry.kind in (FieldEntry.GIVEN, FieldEntry.RETURNED)
            if passes_cash_box and not cash.can_record_on(company, entry.day):
                form.add_error("day", "The cash book for that day is closed. Pick a later day.")
            else:
                field.record(entry, request.user)
                note = " The cash book is updated too." if passes_cash_box else ""
                messages.success(request, f"Recorded.{note}")
                return redirect("money:field_ledger")

    entries = company.field_entries.select_related("officer", "recorded_by", "operation")
    chosen_officer = None

    if office:
        officers = list(company.users.filter(role=User.FIELD_OFFICER, is_active=True).order_by("full_name"))
        for officer in officers:
            officer.holding = field.holding(officer)
        # ?officer=12 shows one officer's entries
        officer_id = request.GET.get("officer", "")
        if officer_id.isdigit():
            chosen_officer = next((officer for officer in officers if officer.pk == int(officer_id)), None)
            if chosen_officer:
                entries = entries.filter(officer=chosen_officer)
        my_holding = None
    else:
        officers = []
        entries = entries.filter(officer=request.user)
        # One card per currency. Below zero means the officer paid from their own pocket.
        my_holding = [
            {"currency": currency, "amount": amount, "owed": amount < 0, "plain": abs(amount)}
            for currency, amount in field.holding(request.user).items()
        ]

    return render(request, "money/field_ledger.html", {
        "office": office,
        "officers": officers,
        "chosen_officer": chosen_officer,
        "my_holding": my_holding,
        "page": Paginator(entries, 50).get_page(request.GET.get("page")),
        "form": form,
    })


@require_POST
@company_required
def delete_field_entry(request, pk):
    company = request.user.company
    entry = get_object_or_404(FieldEntry, pk=pk, company=company)
    if not (request.user.is_manager or entry.recorded_by == request.user):
        raise PermissionDenied

    if entry.cash_entry and not cash.can_record_on(company, entry.cash_entry.day):
        messages.error(request, "This went through the cash box on a day that is now closed, so it cannot be removed.")
    else:
        field.remove(entry)
        messages.success(request, "Entry removed.")
    return redirect("money:field_ledger")
