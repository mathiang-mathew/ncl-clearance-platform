"""
Pages for truck documents.

Only managers and field officers can see documents, as in NimOps.
Anyone who can see them can upload, add files and correct the details.
A file or a whole document can be removed by a manager, or by the person who added it.

Uploads from the page's JavaScript ask for a short JSON answer instead of a new page,
so a slow upload can show its progress and keep the chosen files if something is wrong.
"""

from datetime import date

from django.conf import settings
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from accounts.decorators import roles_required
from accounts.models import User

from .forms import ACCEPT, AddFilesForm, DetailsForm, NewDocumentForm
from .models import Document, DocumentFile

documents_required = roles_required(User.MANAGER, User.FIELD_OFFICER)


def can_see_documents(user):
    return user.role in (User.MANAGER, User.FIELD_OFFICER)


def can_remove(user, added_by_id):
    return user.is_manager or added_by_id == user.pk


def can_remove_document(user, document):
    """A manager, or the person who uploaded it if every file in it is theirs too."""
    if user.is_manager:
        return True
    return document.uploaded_by_id == user.pk and not document.files.exclude(added_by=user).exists()


# ---------- Helpers for uploads sent by the page's JavaScript ----------

def sent_by_script(request):
    return request.headers.get("X-Requested-With") == "XMLHttpRequest"


def go_to(request, url):
    """After a good upload: the script is told where to go, a normal form is sent there."""
    if sent_by_script(request):
        return JsonResponse({"next": url})
    return redirect(url)


def show_problems(request, form, template, context):
    """After a bad upload: the script shows the problems, a normal form shows the page again."""
    if sent_by_script(request):
        problems = [error for errors in form.errors.values() for error in errors]
        return JsonResponse({"problems": problems}, status=400)
    return render(request, template, context)


def save_files(document, checked_files, user):
    for upload, file_type in checked_files:
        item = DocumentFile(document=document, name=upload.name[:255], file_type=file_type, size=upload.size, added_by=user)
        item.file.save(upload.name, upload, save=False)
        item.save()


def picker_settings():
    """What the file picker needs to know: which files, how big, how many."""
    return {"accept": ACCEPT, "max_mb": settings.DOCUMENT_MAX_MB, "max_files": settings.DOCUMENT_MAX_FILES}


def used_titles(company):
    """Document types this company has used before, offered as suggestions while typing."""
    return company.documents.order_by("title").values_list("title", flat=True).distinct()[:60]


# ---------- Pages ----------

def filtered_documents(request):
    """Documents matching the filters, like NimOps: truck number, month, document type."""
    found = (
        request.user.company.documents.select_related("uploaded_by")
        .annotate(file_count=Count("files"))
        .order_by("-uploaded_at", "-pk")  # counting files drops the usual order, so set it again
    )
    filters = {
        "truck": request.GET.get("truck", "").strip(),
        "month": request.GET.get("month", "").strip(),
        "title": request.GET.get("title", "").strip(),
    }
    if filters["truck"]:
        found = found.filter(truck_number__istartswith=filters["truck"])
    if filters["month"]:
        try:
            first = date.fromisoformat(filters["month"] + "-01")
            found = found.filter(uploaded_at__year=first.year, uploaded_at__month=first.month)
        except ValueError:
            filters["month"] = ""
    if filters["title"]:
        found = found.filter(title__icontains=filters["title"])
    return found, filters


@documents_required
def documents(request):
    found, filters = filtered_documents(request)
    return render(request, "documents/documents.html", {
        "page": Paginator(found, 50).get_page(request.GET.get("page")),
        "filters": filters,
        "query": request.GET.urlencode(),
    })


@documents_required
def new_document(request):
    company = request.user.company
    # Coming from a truck's page, the truck number is filled in already
    form = NewDocumentForm(initial={"truck_number": request.GET.get("truck", "")})
    context = {"form": form, "titles": used_titles(company), "picker": picker_settings()}

    if request.method == "POST":
        form = NewDocumentForm(request.POST, request.FILES)
        context["form"] = form
        if not form.is_valid():
            return show_problems(request, form, "documents/new_document.html", context)

        with transaction.atomic():
            document = form.save(commit=False)
            document.company = company
            document.uploaded_by = request.user
            document.save()
            save_files(document, form.cleaned_data["files"], request.user)

        count = len(form.cleaned_data["files"])
        messages.success(request, f"{document.title} saved for {document.truck_number}, {count} file{'s' if count != 1 else ''}.")
        return go_to(request, reverse("documents:document", args=[document.pk]))

    return render(request, "documents/new_document.html", context)


@documents_required
def document_page(request, pk):
    company = request.user.company
    document = get_object_or_404(Document.objects.select_related("uploaded_by"), pk=pk, company=company)
    details_form = DetailsForm(instance=document)
    files_form = AddFilesForm()

    if request.method == "POST":
        action = request.POST.get("action")

        if action == "details":
            details_form = DetailsForm(request.POST, instance=document)
            if details_form.is_valid():
                details_form.save()
                messages.success(request, "Details saved.")
                return redirect("documents:document", pk=document.pk)

        if action == "files":
            files_form = AddFilesForm(request.POST, request.FILES)
            if files_form.is_valid():
                with transaction.atomic():
                    save_files(document, files_form.cleaned_data["files"], request.user)
                count = len(files_form.cleaned_data["files"])
                messages.success(request, f"{count} file{'s' if count != 1 else ''} added.")
                return go_to(request, reverse("documents:document", args=[document.pk]))
            context = page_context(request, document, details_form, files_form)
            return show_problems(request, files_form, "documents/document.html", context)

    return render(request, "documents/document.html", page_context(request, document, details_form, files_form))


def page_context(request, document, details_form, files_form):
    files = list(document.files.all())
    for item in files:
        item.removable = can_remove(request.user, item.added_by_id)
    return {
        "document": document,
        "files": files,
        "details_form": details_form,
        "files_form": files_form,
        "titles": used_titles(document.company),
        "picker": picker_settings(),
        "can_remove_document": can_remove_document(request.user, document),
        "other_documents": document.company.documents.filter(truck_number=document.truck_number).exclude(pk=document.pk)[:10],
    }


@documents_required
def open_file(request, pk):
    """Sends one file to the browser, after checking it belongs to this person's company."""
    item = get_object_or_404(DocumentFile, pk=pk, document__company=request.user.company)
    try:
        handle = item.file.storage.open(item.file.name, "rb")
    except FileNotFoundError:
        raise Http404("This file is missing from the server.")

    download = request.GET.get("download") == "1"
    response = FileResponse(handle, as_attachment=download, filename=item.name, content_type=item.content_type)
    # Only this person's browser may keep a copy, not shared caches along the way
    response["Cache-Control"] = "private, max-age=3600"
    return response


@require_POST
@documents_required
def delete_file(request, pk):
    item = get_object_or_404(DocumentFile.objects.select_related("document"), pk=pk, document__company=request.user.company)
    if not can_remove(request.user, item.added_by_id):
        raise PermissionDenied
    document = item.document
    if document.files.count() == 1:
        messages.error(request, "This is the only file. Remove the whole document instead, or add another file first.")
        return redirect("documents:document", pk=document.pk)
    item.delete()
    messages.success(request, f"{item.name} was removed.")
    return redirect("documents:document", pk=document.pk)


@require_POST
@documents_required
def delete_document(request, pk):
    document = get_object_or_404(Document, pk=pk, company=request.user.company)
    if not can_remove_document(request.user, document):
        raise PermissionDenied
    document.delete()
    messages.success(request, f"{document.title} for {document.truck_number} was removed, with its files.")
    return redirect("documents:documents")
