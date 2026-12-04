"""
Edit as grid: change many operations at once, in a table like a spreadsheet.

Each row of the grid is the normal operation form (OperationForm) with its own
prefix, like "op12-truck_number". So the grid checks every value exactly like
the operation form does, and saves the charges the same way.

The page's JavaScript only sends the rows that changed. Each row also carries the
time the truck was last saved, so if someone else changed it in the meantime,
the grid says so instead of overwriting their work.
"""

from django.db import transaction

from . import operations
from .forms import OperationForm
from .models import Charge

# The details columns, in order, with how wide each box is (see .grid-table in app.css)
DETAIL_COLUMNS = [
    ("day", "Date", "date"),
    ("truck_number", "Truck", "medium"),
    ("container_number", "Container no.", "medium"),
    ("consignee", "Consignee", "wide"),
    ("goods", "Type of goods", "wide"),
    ("facilitator", "Facilitator", "medium"),
    ("status", "Status", "medium"),
]
LAST_COLUMN = ("comment", "Comment", "wide")

CHANGED_BY_SOMEONE_ELSE = "Someone else saved this truck after you opened the grid. Reload the page to see their changes, then try again."


def prefix_for(operation):
    return f"op{operation.pk}"


def seen_stamp(operation):
    """When the truck was last saved, as text, to spot changes made by someone else."""
    return operation.updated_at.isoformat()


class GridRow:
    """One operation in the grid: its form, and the boxes in column order."""

    def __init__(self, operation, form, sent=False):
        self.operation = operation
        self.form = form
        self.sent = sent  # True when this row was changed and sent, so it shows again as changed
        self.prefix = prefix_for(operation)
        self.seen = seen_stamp(operation)

        if form.is_bound:
            self.consignee = form.data.get(f"{self.prefix}-consignee", "")
        else:
            self.consignee = operation.customer.name if operation.customer else ""

        # (column name, box width, form box). The consignee has no form box: the template draws a text box
        self.details = [
            (name, width, None if name == "consignee" else form[name]) for name, _, width in DETAIL_COLUMNS
        ]
        self.charges = [form[OperationForm.charge_field(charge)] for charge in form.once_charges]
        self.comment = form["comment"]
        self.consignee_problem = bool(form.errors.get("customer") or form.errors.get("new_customer")) if form.is_bound else False

        # Each box says which column and truck it is, for screen readers
        labels = {name: label for name, label, _ in DETAIL_COLUMNS + [LAST_COLUMN]}
        labels.update({OperationForm.charge_field(charge): f"{charge.name} {charge.currency}" for charge in form.once_charges})
        for name, label in labels.items():
            if name in form.fields:
                form.fields[name].widget.attrs["aria-label"] = f"{label}, {operation.reference}"

    def problems(self):
        """Every problem in this row, with the column it belongs to, for the line under the row."""
        labels = {name: label for name, label, _ in DETAIL_COLUMNS + [LAST_COLUMN]}
        labels["customer"] = labels["new_customer"] = "Consignee"
        for charge in self.form.once_charges:
            labels[OperationForm.charge_field(charge)] = charge.name
        found = []
        for name, errors in self.form.errors.items():
            for error in errors:
                found.append(f"{labels[name]}: {error}" if name in labels else error)
        return found


def once_charges(company):
    return list(company.charges.filter(is_active=True, kind=Charge.ONCE))


def row_data(post, operation, company):
    """
    The values sent for one row, ready for the operation form.
    The grid has a plain text box for the consignee, so the name is matched here:
    a name on the customer list picks that customer, a new name adds a new one,
    like the "Or a new consignee" box on the operation form.
    """
    prefix = prefix_for(operation)
    data = {key: post.get(key) for key in post if key.startswith(prefix + "-")}

    name = " ".join(data.pop(f"{prefix}-consignee", "").split())
    data[f"{prefix}-customer"] = ""
    data[f"{prefix}-new_customer"] = ""
    if name:
        current = operation.customer
        if current and current.name.lower() == name.lower():
            data[f"{prefix}-customer"] = current.pk
        else:
            match = company.customers.filter(is_active=True, name__iexact=name).first()
            if match:
                data[f"{prefix}-customer"] = match.pk
            else:
                data[f"{prefix}-new_customer"] = name
    data[f"{prefix}-consignee"] = name  # kept so the box shows what was typed if there is a problem
    return data


def build_rows(company, page_operations, post=None):
    """
    The grid's rows for one page of operations.
    With post (the sent form), the rows that were sent are checked; the others show as they are.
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
