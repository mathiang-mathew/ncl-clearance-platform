"""
Truck documents: scans and photos of papers like invoices, permits and receipts.

Like NimOps, documents are found by truck number. One document (for example
"Commercial invoice") can have several files, like the pages of a scan.

Documents are private: only the company's managers and field officers open them.
"""

import uuid

from django.conf import settings
from django.db import models, transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver

from .storage import PrivateStorage

# The file types we accept, by what the file really is, and the type the browser is told
FILE_TYPES = {
    "pdf": "application/pdf",
    "jpg": "image/jpeg",
    "png": "image/png",
}


def file_path(item, filename):
    """
    Each company's files sit in their own folder, by month, under a random name:
    documents/12/2026-12/3f2a...e1.jpg. The name it had on the phone is kept in the database.
    """
    company_id = item.document.company_id
    month = item.document.uploaded_at.strftime("%Y-%m")
    return f"documents/{company_id}/{month}/{uuid.uuid4().hex}.{item.file_type}"


class Document(models.Model):
    company = models.ForeignKey("accounts.Company", on_delete=models.CASCADE, related_name="documents")
    truck_number = models.CharField(max_length=50)
    title = models.CharField("document type or description", max_length=150)

    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-uploaded_at", "-pk"]

    def __str__(self):
        return f"{self.title}, {self.truck_number}"


class DocumentFile(models.Model):
    """One file of a document: a PDF, or a photo or scan of one page."""

    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="files")
    file = models.FileField(upload_to=file_path, storage=PrivateStorage(), max_length=200)
    name = models.CharField(max_length=255)  # the name it had on the phone or computer
    file_type = models.CharField(max_length=3, choices=[(key, key.upper()) for key in FILE_TYPES])
    size = models.PositiveIntegerField()  # in bytes

    added_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["added_at", "pk"]

    def __str__(self):
        return self.name

    @property
    def is_image(self):
        return self.file_type in ("jpg", "png")

    @property
    def content_type(self):
        return FILE_TYPES[self.file_type]


@receiver(post_delete, sender=DocumentFile)
def remove_file_from_disk(sender, instance, **kwargs):
    """When a file is removed from the platform, remove it from the server's disk too."""
    name = instance.file.name
    storage = instance.file.storage
    if name:
        # Wait until the database change is saved, in case it is cancelled
        transaction.on_commit(lambda: storage.delete(name))
