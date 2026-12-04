from django import forms
from django.conf import settings
from django.template.defaultfilters import filesizeformat

from book.forms import tidy_truck_number

from .models import Document

# What the file chooser shows. The real check is on the file's first bytes, below.
ACCEPT = ".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png"


def real_file_type(upload):
    """
    Reads the first bytes of a file to see what it really is. A file name can lie
    ("invoice.pdf" can be anything), but every PDF, JPG and PNG starts the same way.
    Returns "pdf", "jpg", "png", or None for anything else.
    """
    upload.seek(0)
    start = upload.read(8)
    upload.seek(0)
    if start.startswith(b"%PDF-"):
        return "pdf"
    if start.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if start.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    return None


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class FilesField(forms.FileField):
    """
    A file box that takes several files at once. Each file is checked, then the
    field gives back a list of (file, type) pairs, like [(photo, "jpg"), (scan, "pdf")].
    """

    widget = MultipleFileInput

    def clean(self, data, initial=None):
        uploads = data if isinstance(data, (list, tuple)) else ([data] if data else [])
        if not uploads:
            raise forms.ValidationError("Choose at least one file.")

        most = settings.DOCUMENT_MAX_FILES
        if len(uploads) > most:
            raise forms.ValidationError(f"Upload up to {most} files at a time. You chose {len(uploads)}.")

        biggest = settings.DOCUMENT_MAX_MB * 1024 * 1024
        checked = []
        problems = []
        for upload in uploads:
            upload = super().clean(upload, initial)
            file_type = real_file_type(upload)
            if file_type is None:
                problems.append(f"{upload.name} is not a PDF, JPG or PNG file.")
            elif upload.size > biggest:
                problems.append(f"{upload.name} is {filesizeformat(upload.size)}. Each file can be up to {settings.DOCUMENT_MAX_MB} MB.")
            else:
                checked.append((upload, file_type))

        if problems:
            raise forms.ValidationError(problems)
        return checked


class DetailsForm(forms.ModelForm):
    """The truck number and what the document is."""

    class Meta:
        model = Document
        fields = ["truck_number", "title"]
        help_texts = {
            "title": "For example: Commercial invoice, Packing list, Tax receipt.",
        }
        widgets = {
            "truck_number": forms.TextInput(attrs={"autocapitalize": "characters"}),
            "title": forms.TextInput(attrs={"list": "document-titles"}),
        }

    def clean_truck_number(self):
        return tidy_truck_number(self.cleaned_data["truck_number"])

    def clean_title(self):
        return " ".join(self.cleaned_data["title"].split())


class NewDocumentForm(DetailsForm):
    files = FilesField(label="Files")


class AddFilesForm(forms.Form):
    files = FilesField(label="Files")
