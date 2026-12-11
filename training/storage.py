"""Private file storage for course materials.

Files live under ``settings.PROTECTED_MEDIA_ROOT``, outside the public media
folder. The storage has no base URL, so ``.url`` raises instead of producing
a link, and no URL pattern serves the folder. The only way to read a file is
the signed-in download view in ``training.views``.
"""

import os

from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.utils.deconstruct import deconstructible


@deconstructible(path="training.storage.ProtectedStorage")
class ProtectedStorage(FileSystemStorage):
    """A file system storage rooted at PROTECTED_MEDIA_ROOT with no URL.

    The location is read from settings on every access (not cached), so
    tests can point it at a temporary folder.
    """

    def __init__(self):
        super().__init__()

    @property
    def base_location(self):
        return str(settings.PROTECTED_MEDIA_ROOT)

    @property
    def location(self):
        return os.path.abspath(self.base_location)

    @property
    def base_url(self):
        # None makes FileSystemStorage.url() raise "not accessible via a URL".
        return None


protected_storage = ProtectedStorage()
