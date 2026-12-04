"""
Edit as grid: the Business Book as a spreadsheet, like NimOps' grid.

Each row of the grid is the normal operation form (OperationForm), so the grid
checks every value exactly like the operation form does, and saves the charges
the same way.

With JavaScript (static/js/grid.js), each row saves on its own through
save_one(), and new rows can be added or pasted from Excel. Without JavaScript,
the whole page is one form and every row in it is sent (build_rows and save_rows).

Each row carries the time its truck was last saved. If someone else saved the
truck after the grid was opened, the grid says so instead of overwriting their work.
"""

from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.urls import reverse

from . import operations
from .forms import OperationForm
from .models import Charge, Operation

# The details columns before the charges: (field, heading, note under the heading, box width)
DETAIL_COLUMNS = [
    ("day", "Date", "needed", "date"),
    ("truck_number", "Truck", "needed", "medium"),
    ("container_number", "Container no.", "", "medium"),
    ("consignee", "Consignee", "", "wide"),
    ("goods", "Type of goods", "", "wide"),
    ("facilitator", "Facilitator", "", "medium"),
]

CHANGED_BY_SOMEONE_ELSE = "Someone else saved this truck after you opened the grid. Reload the page to see their changes, then try again."


def once_charges(company):
    return list(company.charges.filter(is_active=True, kind=Charge.ONCE))


def currencies_of(charges):
    """The currencies that have charge boxes, like ["SSP"]. Each gets a total column."""
    return sorted({charge.currency for charge in charges})


def prefix_for(operation):
    return f"op{operation.pk}"


def seen_stamp(operation):
    """When the truck was last saved, as text, to spot changes made by someone else."""
    return operation.updated_at.isoformat() if operation and operation.pk else ""


def key(prefix, name):
    return f"{prefix}-{name}" if prefix else name


def match_consignee(data, prefix, operation, company):
    """
    The grid has a plain text box for the consignee, so the typed name is matched here:
    a name on the customer list picks that customer, a new name adds a new one,
    like the "Or a new consignee" box on the operation form.
    """
    name = " ".join((data.get(key(prefix, "consignee")) or "").split())
    data[key(prefix, "customer")] = ""
    data[key(prefix, "new_customer")] = ""
    if name:
        current = operation.customer if operation else None
        if current and current.name.lower() == name.lower():
            data[key(prefix, "customer")] = current.pk
        else:
            match = company.customers.filter(is_active=True, name__iexact=name).first()
            if match:
                data[key(prefix, "customer")] = match.pk
            else:
                data[key(prefix, "new_customer")] = name
    data[key(prefix, "consignee")] = name  # kept, so the box shows what was typed if there is a problem
    return data


class GridRow:
    """One operation in the grid: its form, its boxes in column order, and its totals."""

    def __init__(self, operation, form, sent=False):
        self.operation = operation
        self.form = form
        self.sent = sent  # changed and sent without JavaScript, so it shows again as changed
        self.prefix = form.prefix or ""
        self.seen = seen_stamp(operation)

        if form.is_bound:
            self.consignee = form.data.get(key(self.prefix, "consignee"), "")
        else:
            self.consignee = operation.customer.name if operation and operation.customer else ""

        # Tell each box which column it is, for the page's JavaScript and for screen readers
        reference = operation.reference if operation and operation.pk else "new row"
        headings = {name: heading for name, heading, _, _ in DETAIL_COLUMNS}
        headings.update({"comment": "Comment", "status": "Status"})
        for charge in form.once_charges:
            name = OperationForm.charge_field(charge)
            headings[name] = f"{charge.name} {charge.currency}"
            form.fields[name].widget.attrs["data-currency"] = charge.currency
        for name, heading in headings.items():
            if name in form.fields:
                form.fields[name].widget.attrs.update({"data-field": name, "aria-label": f"{heading}, {reference}"})

        # (column name, box width, form box). The consignee has no form box: the template draws a text box
        self.details = [
            (name, width, None if name == "consignee" else form[name]) for name, _, _, width in DETAIL_COLUMNS
        ]
        self.charges = [form[OperationForm.charge_field(charge)] for charge in form.once_charges]
        self.comment = form["comment"]
        self.status = form["status"]
        self.consignee_problem = bool(form.errors.get("customer") or form.errors.get("new_customer"))

        self.work_out_totals()

    def work_out_totals(self):
        """
        The charges total per currency: the dated entries (which the grid does not show)
        plus the boxes. The page keeps the totals up to date while typing.
        """
        once_ids = {charge.pk for charge in self.form.once_charges}
        currencies = currencies_of(self.form.once_charges)
        self.dated = {currency: Decimal("0") for currency in currencies}
        boxes = {currency: Decimal("0") for currency in currencies}
        self.missing = 0

        if self.operation and self.operation.pk:
            for row in self.operation.charges.all():
                if row.charge_id not in once_ids and row.currency in self.dated:
                    self.dated[row.currency] += row.amount

        for charge in self.form.once_charges:
            value = self.form[OperationForm.charge_field(charge)].value()
            if value in (None, ""):
                self.missing += 1 if charge.required else 0
                continue
            try:
                boxes[charge.currency] += Decimal(str(value))
            except InvalidOperation:
                pass  # a wrong number shows as a problem in its box

        self.totals = [(currency, self.dated[currency], self.dated[currency] + boxes[currency]) for currency in currencies]

    def problems(self):
        """Every problem in this row, with the column it belongs to, for the line under the row."""
        labels = {name: heading for name, heading, _, _ in DETAIL_COLUMNS}
        labels.update({"comment": "Comment", "status": "Status", "customer": "Consignee", "new_customer": "Consignee"})
        for charge in self.form.once_charges:
            labels[OperationForm.charge_field(charge)] = charge.name
        found = []
        for name, errors in self.form.errors.items():
            for error in errors:
                found.append(f"{labels[name]}: {error}" if name in labels else error)
        return found


def blank_row(company, charges, today):
    """The empty row the page copies for "Add row" and for rows pasted from Excel."""
    form = OperationForm(company=company, once_charges=charges, prefix="new",
                         initial={"day": today, "status": Operation.IN_PROGRESS})
    return GridRow(None, form)


# ---------- Saving one row at a time (with JavaScript) ----------

def save_one(company, operation, post, user):
    """
    Saves one row sent by the page: a change to an operation, or a new operation when
    operation is None. Gives back what the page needs to show the result.
    """
    charges = once_charges(company)
    data = match_consignee(post.dict(), "", operation, company)
    form = OperationForm(data, instance=operation, company=company, once_charges=charges)

    if form.is_valid() and operation and post.get("seen") != seen_stamp(operation):
        form.add_error(None, CHANGED_BY_SOMEONE_ELSE)

    if form.errors:
        row = GridRow(operation, form)
        # The page marks the boxes with problems. The consignee box stands for customer and new_customer.
        boxes = {"customer": "consignee", "new_customer": "consignee"}
        return {
            "saved": False,
            "boxes": sorted({boxes.get(name, name) for name in form.errors if name != "__all__"}),
            "problems": row.problems(),
        }

    with transaction.atomic():
        if operation:
            saved = form.save()
        else:
            saved = operations.create(form.save(commit=False), company, user)
        operations.save_once_charges(saved, form.charge_values(), user)

    saved.refresh_from_db()
    return {
        "saved": True,
        "pk": saved.pk,
        "reference": saved.reference,
        "url": reverse("book:operation", args=[saved.pk]),
        "seen": seen_stamp(saved),
        # Tidied values, so the boxes show what was saved ("uax123b" becomes "UAX123B")
        "values": {
            "truck_number": saved.truck_number,
            "container_number": saved.container_number,
            "consignee": saved.customer.name if saved.customer else "",
        },
    }


# ---------- Saving the whole page at once (without JavaScript) ----------

def row_data(post, operation, company):
    """The values sent for one row of the page, ready for the operation form."""
    prefix = prefix_for(operation)
    data = {name: post.get(name) for name in post if name.startswith(prefix + "-")}
    return match_consignee(data, prefix, operation, company)


def build_rows(company, page_operations, post=None):
    """
    The grid's rows for one page of operations.
    With post (the sent page), the rows in it are checked; the others show as they are.
    """
    charges = once_charges(company)
    sent_ids = set()
    if post is not None:
        sent_ids = {int(value) for value in post.getlist("row") if value.isdigit()}

    rows = []
    for operation in page_operations:
        prefix = prefix_for(operation)
        if operation.pk in sent_ids:
            form = OperationForm(row_data(post, operation, company), instance=operation, company=company,
                                 once_charges=charges, prefix=prefix)
            if form.is_valid() and post.get(f"{prefix}-seen") != seen_stamp(operation):
                form.add_error(None, CHANGED_BY_SOMEONE_ELSE)
            rows.append(GridRow(operation, form, sent=True))
        else:
            form = OperationForm(instance=operation, company=company, once_charges=charges, prefix=prefix)
            rows.append(GridRow(operation, form))
    return rows, charges


def save_rows(rows, user):
    """Saves every sent row, all together, only if every one of them is right. Gives back how many were saved."""
    sent = [row for row in rows if row.sent]
    if not sent or any(row.form.errors for row in sent):
        return 0
    with transaction.atomic():
        for row in sent:
            operation = row.form.save()
            operations.save_once_charges(operation, row.form.charge_values(), user)
    return len(sent)
