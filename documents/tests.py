"""
Tests for truck documents. Run them with: python manage.py test documents
"""

import shutil
import tempfile
from pathlib import Path

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from book.models import Operation
from book.tests import make_company, make_user

from .models import Document, DocumentFile

# What real files start with, plus some filler
PDF = b"%PDF-1.4\n" + b"0" * 200
JPG = b"\xff\xd8\xff\xe0" + b"0" * 200
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 200


def upload(name, content):
    return SimpleUploadedFile(name, content)


class DocumentTestCase(TestCase):
    def setUp(self):
        # Each test saves its files in a fresh folder, removed afterwards
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)
        override = override_settings(PRIVATE_FILES_ROOT=Path(self.folder))
        override.enable()
        self.addCleanup(override.disable)

        self.company = make_company("National Carrier Logistics Ltd")
        self.manager = make_user(self.company, User.MANAGER)
        self.officer = make_user(self.company, User.FIELD_OFFICER)
        self.finance = make_user(self.company, User.FINANCE_OFFICER)
        self.other_company = make_company("Other Agency Ltd")
        self.other_manager = make_user(self.other_company, User.MANAGER)

    def send(self, files, truck="uax 123b", title="Commercial invoice", **extra):
        return self.client.post(
            reverse("documents:new_document"),
            {"truck_number": truck, "title": title, "files": files},
            **extra,
        )

    def make_document(self, user=None, truck="UAX 123B", title="Commercial invoice", files=None):
        self.client.force_login(user or self.officer)
        # Following the redirect shows the "saved" message, so it does not appear on later pages
        self.send(files or [upload("page-1.jpg", JPG)], truck=truck, title=title, follow=True)
        return Document.objects.latest("pk")


class UploadTests(DocumentTestCase):
    def test_field_officer_uploads_a_document_with_two_files(self):
        self.client.force_login(self.officer)
        response = self.send([upload("invoice.pdf", PDF), upload("photo.png", PNG)])

        document = Document.objects.get()
        self.assertRedirects(response, reverse("documents:document", args=[document.pk]))
        self.assertEqual(document.truck_number, "UAX 123B")  # tidied like the Business Book
        self.assertEqual(document.company, self.company)
        self.assertEqual(document.uploaded_by, self.officer)
        self.assertEqual([(f.name, f.file_type) for f in document.files.all()], [("invoice.pdf", "pdf"), ("photo.png", "png")])

        # Saved in the private folder, in the company's own folder, under a random name
        saved = document.files.first().file
        self.assertTrue(Path(self.folder, saved.name).exists())
        self.assertTrue(saved.name.startswith(f"documents/{self.company.pk}/"))
        self.assertNotIn("invoice", saved.name)

    def test_private_files_have_no_web_address(self):
        document = self.make_document()
        with self.assertRaises(ValueError):
            document.files.first().file.url

    def test_a_file_pretending_to_be_a_pdf_is_refused(self):
        self.client.force_login(self.officer)
        response = self.send([upload("invoice.pdf", b"MZ this is a program, not a PDF")])
        self.assertContains(response, "invoice.pdf is not a PDF, JPG or PNG file.")
        self.assertFalse(Document.objects.exists())

    def test_a_jpg_named_pdf_is_saved_as_what_it_really_is(self):
        self.client.force_login(self.officer)
        self.send([upload("scan.pdf", JPG)])
        self.assertEqual(DocumentFile.objects.get().file_type, "jpg")

    @override_settings(DOCUMENT_MAX_MB=1)
    def test_files_over_the_size_limit_are_refused(self):
        self.client.force_login(self.officer)
        response = self.send([upload("big.jpg", JPG + b"0" * (1024 * 1024))])
        self.assertContains(response, "Each file can be up to 1 MB.")
        self.assertFalse(Document.objects.exists())

    @override_settings(DOCUMENT_MAX_FILES=2)
    def test_too_many_files_at_once_are_refused(self):
        self.client.force_login(self.officer)
        response = self.send([upload(f"page-{n}.jpg", JPG) for n in range(3)])
        self.assertContains(response, "Upload up to 2 files at a time.")

    def test_at_least_one_file_is_needed(self):
        self.client.force_login(self.officer)
        response = self.send([])
        self.assertContains(response, "Choose at least one file.")

    def test_the_page_script_gets_short_answers(self):
        self.client.force_login(self.officer)
        script = {"HTTP_X_REQUESTED_WITH": "XMLHttpRequest"}

        good = self.send([upload("page.jpg", JPG)], **script)
        self.assertEqual(good.json(), {"next": reverse("documents:document", args=[Document.objects.get().pk])})

        bad = self.send([upload("notes.txt", b"hello")], **script)
        self.assertEqual(bad.status_code, 400)
        self.assertIn("notes.txt is not a PDF, JPG or PNG file.", bad.json()["problems"])

    def test_more_files_can_be_added_later(self):
        document = self.make_document()
        self.client.force_login(self.manager)
        self.client.post(reverse("documents:document", args=[document.pk]), {"action": "files", "files": [upload("page-2.jpg", JPG)]})
        self.assertEqual(document.files.count(), 2)
        self.assertEqual(document.files.last().added_by, self.manager)

    def test_details_can_be_corrected(self):
        document = self.make_document()
        self.client.post(reverse("documents:document", args=[document.pk]), {"action": "details", "truck_number": "ssd 456a", "title": "Packing  list"})
        document.refresh_from_db()
        self.assertEqual((document.truck_number, document.title), ("SSD 456A", "Packing list"))


class PrivacyTests(DocumentTestCase):
    def test_finance_officers_cannot_open_documents(self):
        document = self.make_document()
        self.client.force_login(self.finance)
        for url in [
            reverse("documents:documents"),
            reverse("documents:new_document"),
            reverse("documents:document", args=[document.pk]),
            reverse("documents:open_file", args=[document.files.first().pk]),
        ]:
            self.assertEqual(self.client.get(url).status_code, 403, url)

    def test_another_company_cannot_see_or_open_them(self):
        document = self.make_document()
        self.client.force_login(self.other_manager)
        self.assertNotContains(self.client.get(reverse("documents:documents")), "UAX 123B")
        self.assertEqual(self.client.get(reverse("documents:document", args=[document.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("documents:open_file", args=[document.files.first().pk])).status_code, 404)

    def test_files_open_in_the_browser_or_download(self):
        document = self.make_document(files=[upload("invoice.pdf", PDF)])
        item = document.files.first()

        opened = self.client.get(reverse("documents:open_file", args=[item.pk]))
        self.assertEqual(opened["Content-Type"], "application/pdf")
        self.assertTrue(opened["Content-Disposition"].startswith("inline"))
        self.assertIn("private", opened["Cache-Control"])
        self.assertEqual(b"".join(opened.streaming_content), PDF)

        downloaded = self.client.get(reverse("documents:open_file", args=[item.pk]), {"download": "1"})
        self.assertTrue(downloaded["Content-Disposition"].startswith("attachment"))


class ListAndRemoveTests(DocumentTestCase):
    def test_filters_by_truck_month_and_type(self):
        self.make_document(truck="UAX 123B", title="Commercial invoice")
        self.make_document(truck="SSD 456A", title="Tax receipt")
        this_month = timezone.localdate().strftime("%Y-%m")
        url = reverse("documents:documents")

        page = self.client.get(url, {"truck": "uax"})
        self.assertContains(page, "UAX 123B")
        self.assertNotContains(page, "SSD 456A")

        page = self.client.get(url, {"title": "receipt"})
        self.assertContains(page, "SSD 456A")
        self.assertNotContains(page, "UAX 123B")

        self.assertContains(self.client.get(url, {"month": this_month}), "SSD 456A")
        self.assertContains(self.client.get(url, {"month": "2020-01"}), "No documents match")

    def test_people_remove_their_own_files_and_managers_remove_any(self):
        document = self.make_document(user=self.officer, files=[upload("a.jpg", JPG), upload("b.jpg", JPG)])
        self.client.force_login(self.manager)
        self.client.post(reverse("documents:document", args=[document.pk]), {"action": "files", "files": [upload("c.jpg", JPG)]})
        managers_file = document.files.get(name="c.jpg")

        # The field officer cannot remove the manager's file, or the whole document now
        self.client.force_login(self.officer)
        self.assertEqual(self.client.post(reverse("documents:delete_file", args=[managers_file.pk])).status_code, 403)
        self.assertEqual(self.client.post(reverse("documents:delete_document", args=[document.pk])).status_code, 403)

        # But can remove their own, and the file leaves the disk too
        own = document.files.get(name="a.jpg")
        path = Path(self.folder, own.file.name)
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse("documents:delete_file", args=[own.pk]))
        self.assertFalse(DocumentFile.objects.filter(pk=own.pk).exists())
        self.assertFalse(path.exists())

    def test_the_last_file_stays_until_the_document_is_removed(self):
        document = self.make_document()
        only = document.files.first()
        self.client.post(reverse("documents:delete_file", args=[only.pk]))
        self.assertTrue(DocumentFile.objects.filter(pk=only.pk).exists())

        self.client.force_login(self.manager)
        paths = [Path(self.folder, item.file.name) for item in document.files.all()]
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(reverse("documents:delete_document", args=[document.pk]))
        self.assertRedirects(response, reverse("documents:documents"))
        self.assertFalse(Document.objects.exists())
        self.assertFalse(any(path.exists() for path in paths))

    def test_truck_page_in_the_business_book_lists_its_documents(self):
        self.make_document(truck="UAX 123B", title="Commercial invoice")
        operation = Operation.objects.create(
            company=self.company, number=1, reference="NCL-2026-000001", day=timezone.localdate(), truck_number="UAX 123B"
        )
        url = reverse("book:operation", args=[operation.pk])

        self.client.force_login(self.officer)
        self.assertContains(self.client.get(url), "Commercial invoice")

        self.client.force_login(self.finance)
        self.assertNotContains(self.client.get(url), "Commercial invoice")
