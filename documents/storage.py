"""
Where truck documents are saved on the server.

Company logos go in the public media folder. Documents must not, because anyone
with the address could open them. So they go in a private folder
(PRIVATE_FILES_ROOT in settings) that has no web address at all.
"""

import os

from django.conf import settings
from django.core.files.storage import FileSystemStorage


class PrivateStorage(FileSystemStorage):
    """Saves files in PRIVATE_FILES_ROOT. The files have no web address of their own."""

    # Read from settings each time, so tests can point it at a temporary folder
    @property
    def base_location(self):
        return settings.PRIVATE_FILES_ROOT

    @property
    def location(self):
        return os.path.abspath(self.base_location)

    # No address: calling .url on a document file raises an error instead of leaking it
    @property
    def base_url(self):
        return None
