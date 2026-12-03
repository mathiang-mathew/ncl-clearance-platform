"""
Pages for customers and the charge list.

Everyone in the company can see both lists.
- Customers: anyone can add or edit one, since field officers meet them at the border.
  Only managers switch a customer off.
- Charges: only managers and finance officers add, edit or switch them off,
  because the amounts affect what customers are asked to pay.
"""

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.decorators import company_required, manager_required
from accounts.models import User

from .forms import ChargeForm, CustomerForm
from .models import Charge, Customer


def can_manage_charges(user):
    return user.role in (User.MANAGER, User.FINANCE_OFFICER)


# ---------- Customers ----------

@company_required
def customers(request):
    company = request.user.company
    form = CustomerForm(company=company)

    if request.method == "POST":
        form = CustomerForm(request.POST, company=company)
        if form.is_valid():
            customer = form.save(commit=False)
            customer.company = company
            customer.created_by = request.user
            customer.save()
            messages.success(request, f"{customer.name} added to your customers.")
            return redirect("book:customers")

    # Search by name, phone or town, for example ?q=kampala
    search = request.GET.get("q", "").strip()
    listed = company.customers.order_by("-is_active", "name")
    if search:
        listed = listed.filter(Q(name__icontains=search) | Q(phone__icontains=search) | Q(town__icontains=search))

    page = Paginator(listed, 50).get_page(request.GET.get("page"))

    return render(request, "book/customers.html", {
        "form": form,
        "page": page,
        "search": search,
        "total": company.customers.filter(is_active=True).count(),
    })


@company_required
def edit_customer(request, pk):
    customer = get_object_or_404(Customer, pk=pk, company=request.user.company)
    form = CustomerForm(instance=customer, company=request.user.company)

    if request.method == "POST":
        form = CustomerForm(request.POST, instance=customer, company=request.user.company)
        if form.is_valid():
            form.save()
            messages.success(request, f"Saved {customer.name}.")
            return redirect("book:customers")

    return render(request, "book/edit_customer.html", {"customer": customer, "form": form})


@require_POST
@manager_required
def switch_customer(request, pk):
    customer = get_object_or_404(Customer, pk=pk, company=request.user.company)
    customer.is_active = not customer.is_active
    customer.save()
    state = "back on" if customer.is_active else "off. They stay in old records but not in new ones"
    messages.success(request, f"{customer.name} is switched {state}.")
    return redirect("book:edit_customer", pk=customer.pk)


# ---------- Charges ----------

@company_required
def charges(request):
    company = request.user.company
    can_manage = can_manage_charges(request.user)
    form = ChargeForm(company=company)

    if request.method == "POST":
        if not can_manage:
            raise PermissionDenied
        form = ChargeForm(request.POST, company=company)
        if form.is_valid():
            charge = form.save(commit=False)
            charge.company = company
            charge.save()
            messages.success(request, f"{charge.name} added to your charges.")
            return redirect("book:charges")

    return render(request, "book/charges.html", {
        "form": form,
        "can_manage": can_manage,
        "charges": company.charges.order_by("-is_active", "currency", "name"),
    })


@company_required
def edit_charge(request, pk):
    if not can_manage_charges(request.user):
        raise PermissionDenied
    charge = get_object_or_404(Charge, pk=pk, company=request.user.company)
    form = ChargeForm(instance=charge, company=request.user.company)

    if request.method == "POST":
        if request.POST.get("action") == "switch":
            charge.is_active = not charge.is_active
            charge.save()
            state = "back on" if charge.is_active else "off. It stays in old records but is not offered for new trucks"
            messages.success(request, f"{charge.name} is switched {state}.")
            return redirect("book:charges")

        form = ChargeForm(request.POST, instance=charge, company=request.user.company)
        if form.is_valid():
            form.save()
            messages.success(request, f"Saved {charge.name}.")
            return redirect("book:charges")

    return render(request, "book/edit_charge.html", {"charge": charge, "form": form})
