"""
Pages for announcements, leave and staff debts.

Leave and debts work the same way, so they share the small helpers at the
bottom of this file: a staff member asks, a manager approves or declines,
and the person gets an email with the decision.
"""

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db.models import Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.decorators import company_required, manager_required
from accounts.emails import send_request_decision_email

from .forms import AnnouncementForm, DebtForm, LeaveForm
from .models import Announcement, DebtRequest, LeaveRequest


# ---------- Announcements ----------

@company_required
def announcements(request):
    company = request.user.company
    form = AnnouncementForm()

    if request.method == "POST":
        if not request.user.is_manager:
            raise PermissionDenied
        form = AnnouncementForm(request.POST)
        if form.is_valid():
            announcement = form.save(commit=False)
            announcement.company = company
            announcement.posted_by = request.user
            announcement.save()
            messages.success(request, "Announcement posted. Everyone sees it on their workspace.")
            return redirect("team:announcements")

    return render(request, "team/announcements.html", {
        "announcements": company.announcements.select_related("posted_by"),
        "form": form,
    })


@require_POST
@manager_required
def delete_announcement(request, pk):
    announcement = get_object_or_404(Announcement, pk=pk, company=request.user.company)
    announcement.delete()
    messages.success(request, "Announcement removed.")
    return redirect("team:announcements")


# ---------- Leave ----------

@company_required
def leave(request):
    return requests_page(request, LeaveRequest, LeaveForm, "team/leave.html", "Leave request sent. A manager will decide.")


@require_POST
@manager_required
def decide_leave(request, pk):
    item = decide(request, LeaveRequest, pk)
    detail = f"for {item.days} day{'s' if item.days != 1 else ''}, {item.starts_on:%d %b} to {item.ends_on:%d %b %Y}"
    send_request_decision_email(item, "leave request", detail)
    return redirect("team:leave")


@require_POST
@company_required
def withdraw_leave(request, pk):
    withdraw(request, LeaveRequest, pk)
    return redirect("team:leave")


# ---------- Staff debts ----------

@company_required
def debts(request):
    return requests_page(request, DebtRequest, DebtForm, "team/debts.html", "Debt request sent. A manager will decide.")


@require_POST
@manager_required
def decide_debt(request, pk):
    item = decide(request, DebtRequest, pk)
    send_request_decision_email(item, "debt request", f"for {item.amount_display}")
    return redirect("team:debts")


@require_POST
@company_required
def withdraw_debt(request, pk):
    withdraw(request, DebtRequest, pk)
    return redirect("team:debts")


@require_POST
@manager_required
def debt_repaid(request, pk):
    debt = get_object_or_404(DebtRequest, pk=pk, company=request.user.company, status=DebtRequest.APPROVED)
    if debt.person == request.user:
        # Another manager confirms your own debt is paid back
        raise PermissionDenied
    debt.status = DebtRequest.REPAID
    debt.repaid_at = timezone.now()
    debt.save()
    messages.success(request, f"Marked {debt.person.full_name}'s debt of {debt.amount_display} as paid back.")
    return redirect("team:debts")


# ---------- Shared by leave and debts ----------

def requests_page(request, model, form_class, template, sent_message):
    company = request.user.company
    form = form_class()

    if request.method == "POST":
        form = form_class(request.POST)
        if form.is_valid():
            item = form.save(commit=False)
            item.company = company
            item.person = request.user
            item.save()
            messages.success(request, sent_message)
            return redirect(request.path)

    context = {
        "form": form,
        "mine": model.objects.filter(company=company, person=request.user),
    }

    if request.user.is_manager:
        # Managers decide on everyone else's requests. Their own go to another manager.
        others = model.objects.filter(company=company).exclude(person=request.user).select_related("person", "decided_by")
        context["waiting"] = others.filter(status=model.PENDING)
        context["decided"] = others.exclude(status=model.PENDING)[:30]
        if model is DebtRequest:
            context["owing_totals"] = (
                others.filter(status=DebtRequest.APPROVED).values("currency").annotate(total=Sum("amount")).order_by("currency")
            )

    return render(request, template, context)


def decide(request, model, pk):
    item = get_object_or_404(model, pk=pk, company=request.user.company, status=model.PENDING)
    if item.person == request.user:
        raise PermissionDenied

    approve = request.POST.get("decision") == "approve"
    note = request.POST.get("note", "").strip()[:200]
    item.decide(approve, request.user, note)

    word = "Approved" if approve else "Declined"
    messages.success(request, f"{word}. {item.person.full_name} has been emailed.")
    return item


def withdraw(request, model, pk):
    # You can only withdraw your own request, and only before a manager decides
    item = get_object_or_404(model, pk=pk, company=request.user.company, person=request.user, status=model.PENDING)
    item.delete()
    messages.success(request, "Request withdrawn.")
