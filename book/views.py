"""
Pages for the Business Book (operations), customers and the charge list.

Everyone in the company can see both lists.
- Customers: anyone can add or edit one, since field officers meet them at the border.
  Only managers switch a customer off.
- Charges: only managers and finance officers add, edit or switch them off,
  because the amounts affect what customers are asked to pay.
"""

import csv
from datetime import date
from decimal import Decimal

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.decorators import company_required, manager_required
from accounts.models import User
from money import cash

from . import grid, operations
from .forms import BondForm, ChargeForm, CustomerForm, DatedEntryForm, OperationForm, OperationPaymentForm
from .models import Bond, Charge, Customer, Operation, OperationCharge, OperationPayment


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
        "charges": company.charges.order_by("-is_active", "currency", "sort_order", "name"),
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


@require_POST
@company_required
def load_standard_charges(request):
    if not can_manage_charges(request.user):
        raise PermissionDenied
    added = operations.load_standard_charges(request.user.company)
    messages.success(request, f"Added {added} standard charge{'s' if added != 1 else ''}. Change or switch off any you do not use.")
    return redirect("book:charges")


# ---------- Business Book ----------

def filtered_operations(request):
    """The operations matching the filters at the top of the book, like NimOps: truck, consignee, month, status."""
    company = request.user.company
    found = company.operations.select_related("customer")
    filters = {
        "truck": request.GET.get("truck", "").strip(),
        "consignee": request.GET.get("consignee", "").strip(),
        "month": request.GET.get("month", "").strip(),
        "status": request.GET.get("status", ""),
    }
    if filters["truck"]:
        found = found.filter(truck_number__istartswith=filters["truck"])
    if filters["consignee"]:
        found = found.filter(customer__name__icontains=filters["consignee"])
    if filters["month"]:
        # From a month box, like 2026-12
        try:
            first = date.fromisoformat(filters["month"] + "-01")
            found = found.filter(day__year=first.year, day__month=first.month)
        except ValueError:
            filters["month"] = ""
    if filters["status"] in dict(Operation.STATUS_CHOICES):
        found = found.filter(status=filters["status"])
    else:
        filters["status"] = ""
    return found, filters


@company_required
def business_book(request):
    company = request.user.company
    found, filters = filtered_operations(request)
    page = Paginator(operations.with_totals(found), 50).get_page(request.GET.get("page"))

    missing = operations.missing_counts(company, page.object_list)
    for operation in page.object_list:
        operation.missing = missing[operation.pk]
        operation.owed_ssp = operation.charged_ssp - operation.paid_ssp
        operation.owed_usd = operation.charged_usd - operation.paid_usd

    return render(request, "book/business_book.html", {
        "page": page,
        "filters": filters,
        "statuses": Operation.STATUS_CHOICES,
        "query": request.GET.urlencode(),
        "owed": operations.owed_by_customers(company),
        "in_progress": company.operations.filter(status=Operation.IN_PROGRESS).count(),
    })


@company_required
def edit_as_grid(request):
    """
    The operations in the current filter, in a table like a spreadsheet, as in NimOps.
    With JavaScript each row saves on its own (grid_save_row below). Without it, this page
    is one form: the sent rows are saved together, and only if every one of them is right.
    """
    company = request.user.company
    found, filters = filtered_operations(request)
    page = Paginator(found.prefetch_related("charges"), 50).get_page(request.GET.get("page"))

    if request.method == "POST":
        rows, charges = grid.build_rows(company, page.object_list, request.POST)
        saved = grid.save_rows(rows, request.user)
        if saved:
            messages.success(request, f"Saved {saved} operation{'s' if saved != 1 else ''}.")
            return redirect(request.get_full_path())
        if any(row.sent for row in rows):
            messages.error(request, "Nothing was saved yet. Fix the rows marked in red, then save again.")
    else:
        rows, charges = grid.build_rows(company, page.object_list)

    currencies = grid.currencies_of(charges)
    return render(request, "book/grid.html", {
        "page": page,
        "rows": rows,
        "blank": grid.blank_row(company, charges, timezone.localdate()),
        "charges": charges,
        "currencies": currencies,
        "detail_columns": grid.DETAIL_COLUMNS,
        "column_count": len(grid.DETAIL_COLUMNS) + len(charges) + len(currencies) + 5,
        "filters": filters,
        "statuses": Operation.STATUS_CHOICES,
        "query": request.GET.urlencode(),
        "customer_names": company.customers.filter(is_active=True).order_by("name").values_list("name", flat=True),
    })


@require_POST
@company_required
def grid_save_row(request):
    """Saves one row of the grid, sent by the page's JavaScript. An empty operation number adds a new operation."""
    company = request.user.company
    pk = request.POST.get("operation", "")
    operation = None
    if pk:
        operation = get_object_or_404(Operation.objects.prefetch_related("charges"), pk=pk, company=company)
    result = grid.save_one(company, operation, request.POST, request.user)
    return JsonResponse(result, status=200 if result["saved"] else 400)


@company_required
def export_business_book(request):
    """The operations in the current filter, as a file that opens in Excel."""
    found, filters = filtered_operations(request)
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="business-book-{timezone.localdate()}.csv"'
    writer = csv.writer(response)
    writer.writerow([
        "Reference", "Date", "Truck", "Container no.", "Consignee", "Type of goods", "Facilitator",
        "SSP charges", "SSP paid", "SSP owed", "USD charges", "USD paid", "USD owed", "Status", "Comment",
    ])
    for operation in operations.with_totals(found):
        writer.writerow([
            operation.reference, operation.day.isoformat(), operation.truck_number, operation.container_number,
            operation.customer.name if operation.customer else "", operation.goods, operation.facilitator,
            operation.charged_ssp, operation.paid_ssp, operation.charged_ssp - operation.paid_ssp,
            operation.charged_usd, operation.paid_usd, operation.charged_usd - operation.paid_usd,
            operation.get_status_display(), operation.comment,
        ])
    return response


@company_required
def new_operation(request):
    company = request.user.company
    form = OperationForm(company=company, initial={"day": timezone.localdate()})

    if request.method == "POST":
        form = OperationForm(request.POST, company=company)
        if form.is_valid():
            operation = operations.create(form.save(commit=False), company, request.user)
            operations.save_once_charges(operation, form.charge_values(), request.user)
            messages.success(request, f"{operation.reference} saved for truck {operation.truck_number}.")
            return redirect("book:operation", pk=operation.pk)

    return render(request, "book/operation_form.html", {"form": form})


@company_required
def edit_operation(request, pk):
    company = request.user.company
    operation = get_object_or_404(Operation, pk=pk, company=company)
    form = OperationForm(instance=operation, company=company)

    if request.method == "POST":
        form = OperationForm(request.POST, instance=operation, company=company)
        if form.is_valid():
            form.save()
            operations.save_once_charges(operation, form.charge_values(), request.user)
            messages.success(request, f"Saved {operation.reference}.")
            return redirect("book:operation", pk=operation.pk)

    return render(request, "book/operation_form.html", {"form": form, "operation": operation})


@company_required
def operation_page(request, pk):
    company = request.user.company
    operation = get_object_or_404(Operation.objects.select_related("customer", "created_by"), pk=pk, company=company)
    handles_money = can_manage_charges(request.user)
    today = timezone.localdate()
    entry_form = DatedEntryForm(company=company, initial={"day": today})
    payment_form = OperationPaymentForm(company=company, initial={"paid_on": today})

    if request.method == "POST":
        action = request.POST.get("action")

        if action == "status":
            if request.POST.get("status") in dict(Operation.STATUS_CHOICES):
                operation.status = request.POST["status"]
                operation.save()
                messages.success(request, f"{operation.reference} is now {operation.get_status_display().lower()}.")
            return redirect("book:operation", pk=operation.pk)

        if action == "entry":
            entry_form = DatedEntryForm(request.POST, company=company)
            if entry_form.is_valid():
                charge = entry_form.cleaned_data["charge"]
                OperationCharge.objects.create(
                    operation=operation,
                    charge=charge,
                    name=charge.name,
                    currency=charge.currency,
                    amount=entry_form.cleaned_data["amount"],
                    day=entry_form.cleaned_data["day"],
                    remarks=entry_form.cleaned_data["remarks"],
                    created_by=request.user,
                )
                messages.success(request, f"{charge.name} added.")
                return redirect("book:operation", pk=operation.pk)

        if action == "payment":
            # Money coming in is for managers and finance officers
            if not handles_money:
                raise PermissionDenied
            payment_form = OperationPaymentForm(request.POST, company=company)
            if payment_form.is_valid():
                payment = payment_form.save(commit=False)
                payment.operation = operation
                if payment.method == OperationPayment.CASH and not cash.can_record_on(company, payment.paid_on):
                    payment_form.add_error("paid_on", "The cash book for that day is closed. Pick a later day.")
                else:
                    operations.record_payment(payment, request.user, payment_form.cleaned_data.get("bank_account"))
                    place = "the cash book" if payment.method == OperationPayment.CASH else "the bank account"
                    messages.success(request, f"Payment recorded. It is in {place} too.")
                    return redirect("book:operation", pk=operation.pk)

    # Scans and photos for this truck, for the people allowed to see documents
    documents = None
    if request.user.role in (User.MANAGER, User.FIELD_OFFICER):
        documents = (
            company.documents.filter(truck_number=operation.truck_number)
            .annotate(file_count=Count("files"))
            .order_by("-uploaded_at")
        )

    once_ids = set(company.charges.filter(kind=Charge.ONCE).values_list("pk", flat=True))
    charges = list(operation.charges.select_related("created_by"))
    missing = [charge for charge in operations.required_charges(company) if charge.pk not in {row.charge_id for row in charges}]

    return render(request, "book/operation.html", {
        "operation": operation,
        "money": operations.money_rows(operation),
        "once_charges": [row for row in charges if row.charge_id in once_ids],
        "dated_entries": [row for row in charges if row.charge_id not in once_ids],
        "missing": missing,
        "payments": operation.payments.select_related("received_by", "bank_entry__account"),
        "spending": operation.field_entries.filter(kind="spent").select_related("officer"),
        "statuses": Operation.STATUS_CHOICES,
        "entry_form": entry_form,
        "payment_form": payment_form,
        "handles_money": handles_money,
        "documents": documents,
    })


@require_POST
@company_required
def delete_operation_charge(request, pk):
    entry = get_object_or_404(OperationCharge, pk=pk, operation__company=request.user.company)
    if not (request.user.is_manager or entry.created_by == request.user):
        raise PermissionDenied
    entry.delete()
    messages.success(request, f"{entry.name} removed.")
    return redirect("book:operation", pk=entry.operation_id)


@require_POST
@company_required
def delete_operation_payment(request, pk):
    company = request.user.company
    payment = get_object_or_404(OperationPayment, pk=pk, operation__company=company)
    if not can_manage_charges(request.user):
        raise PermissionDenied
    if payment.cash_entry and not cash.can_record_on(company, payment.cash_entry.day):
        messages.error(request, "This cash payment is on a day that is now closed in the cash book, so it cannot be removed.")
    else:
        operations.remove_payment(payment)
        messages.success(request, "Payment removed, together with its cash book or bank entry.")
    return redirect("book:operation", pk=payment.operation_id)


# ---------- Bonds Registry ----------

def complete_bond_q():
    """Bonds with every needed field filled in, as a database filter."""
    condition = Q(packages__isnull=False)
    for name in Bond.NEEDED_FIELDS:
        if name != "packages":
            condition &= ~Q(**{name: ""})
    return condition


def filtered_bonds(request):
    found = request.user.company.bonds.all()
    filters = {
        "truck": request.GET.get("truck", "").strip(),
        "month": request.GET.get("month", "").strip(),
        "status": request.GET.get("status", ""),
    }
    if filters["truck"]:
        found = found.filter(truck_number__istartswith=filters["truck"])
    if filters["month"]:
        try:
            first = date.fromisoformat(filters["month"] + "-01")
            found = found.filter(day__year=first.year, day__month=first.month)
        except ValueError:
            filters["month"] = ""
    if filters["status"] == "complete":
        found = found.filter(complete_bond_q())
    elif filters["status"] == "draft":
        found = found.exclude(complete_bond_q())
    else:
        filters["status"] = ""
    return found, filters


@company_required
def bonds(request):
    found, filters = filtered_bonds(request)
    return render(request, "book/bonds.html", {
        "page": Paginator(found, 50).get_page(request.GET.get("page")),
        "filters": filters,
        "query": request.GET.urlencode(),
        "drafts": request.user.company.bonds.exclude(complete_bond_q()).count(),
    })


@company_required
def export_bonds(request):
    found, filters = filtered_bonds(request)
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="bonds-{timezone.localdate()}.csv"'
    writer = csv.writer(response)
    writer.writerow(["Date", "Truck", "Container no.", "Consignee", "Goods description", "Packages",
                     "CVET declaration", "CUDA/CUDABO", "Status", "Comment"])
    for bond in found:
        writer.writerow([
            bond.day.isoformat(), bond.truck_number, bond.container_number, bond.consignee, bond.goods,
            bond.packages if bond.packages is not None else "", bond.cvet_declaration, bond.cuda,
            "Complete" if bond.is_complete else "Draft", bond.comment,
        ])
    return response


@company_required
def bond_form(request, pk=None):
    """Adds a new bond, or edits one when pk is given."""
    company = request.user.company
    bond = get_object_or_404(Bond, pk=pk, company=company) if pk else None
    form = BondForm(instance=bond, company=company, initial=None if bond else {"day": timezone.localdate()})

    if request.method == "POST":
        form = BondForm(request.POST, instance=bond, company=company)
        if form.is_valid():
            saved = form.save(commit=False)
            if not bond:
                saved.company = company
                saved.created_by = request.user
            saved.save()
            state = "complete" if saved.is_complete else "saved as a draft. Finish it whenever the details arrive"
            messages.success(request, f"The bond for {saved.truck_number} is {state}.")
            return redirect("book:bonds")

    return render(request, "book/bond_form.html", {"form": form, "bond": bond})


@require_POST
@manager_required
def delete_bond(request, pk):
    bond = get_object_or_404(Bond, pk=pk, company=request.user.company)
    bond.delete()
    messages.success(request, f"The bond for {bond.truck_number} was removed.")
    return redirect("book:bonds")


# ---------- Consignee statement ----------

@company_required
def customer_statement(request, pk):
    """Every operation for one consignee, with charges, payments and what they still owe. Made for printing."""
    company = request.user.company
    customer = get_object_or_404(Customer, pk=pk, company=company)
    rows = list(operations.with_totals(customer.operations.order_by("day", "number")))

    totals = {}
    for currency in ("SSP", "USD"):
        key = currency.lower()
        charged = sum((getattr(row, f"charged_{key}") for row in rows), Decimal("0"))
        paid = sum((getattr(row, f"paid_{key}") for row in rows), Decimal("0"))
        totals[currency] = {"charged": charged, "paid": paid, "owed": charged - paid}

    return render(request, "book/statement.html", {
        "company": company,
        "customer": customer,
        "rows": rows,
        "totals": totals,
        "today": timezone.localdate(),
    })
