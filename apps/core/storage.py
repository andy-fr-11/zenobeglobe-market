import mimetypes
import os
from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import FileSystemStorage, Storage
from django.urls import reverse
from django.utils.deconstruct import deconstructible


@deconstructible
class VercelBlobStorage(Storage):
    """Django file storage backed by one explicitly selected Vercel Blob store."""

    def __init__(self, access="private", store_env="BLOD_STORE_ID"):
        self.access = access
        self.store_env = store_env

    @property
    def _local_storage(self):
        return FileSystemStorage()

    def _use_local_storage(self):
        return settings.DEBUG and os.environ.get("VERCEL_BLOB_FORCE_REMOTE") != "1"

    def _credentials(self):
        from vercel import blob as blob_api

        token = os.environ.get("VERCEL_OIDC_TOKEN")
        store_id = os.environ.get(self.store_env)
        if not token or not store_id:
            raise RuntimeError(
                f"Vercel Blob needs VERCEL_OIDC_TOKEN and {self.store_env}. "
                "Connect the store to this Vercel project and redeploy."
            )
        return blob_api.BlobCredentials(
            token=token,
            store_id=store_id,
            kind=blob_api.CredentialKind.OIDC,
        )

    def _call_blob(self, function, *args, **kwargs):
        from vercel.api import session
        from vercel.blob.sync import SyncBlobServiceOptions

        options = SyncBlobServiceOptions(credentials_factory=self._credentials)
        with session(service_options=[options]):
            return function(*args, **kwargs)

    def _open(self, name, mode="rb"):
        if self._use_local_storage():
            return self._local_storage.open(name, mode)
        from vercel.blob import sync as blob

        result = self._call_blob(blob.get_blob, name, access=self.access)
        return ContentFile(result.body, name=name)

    def _save(self, name, content):
        if self._use_local_storage():
            return self._local_storage.save(name, content)
        from vercel.blob import sync as blob

        size = content.size
        content_type = getattr(content, "content_type", None) or mimetypes.guess_type(name)[0]
        uploaded = self._call_blob(
            blob.put_blob,
            name,
            content.chunks(),
            access=self.access,
            content_length=size,
            content_type=content_type,
            add_random_suffix=True,
        )
        return uploaded.pathname

    def delete(self, name):
        if self._use_local_storage():
            return self._local_storage.delete(name)
        from vercel.blob import sync as blob

        self._call_blob(blob.delete_blob, name)

    def exists(self, name):
        if self._use_local_storage():
            return self._local_storage.exists(name)
        from vercel.blob import sync as blob

        try:
            self._call_blob(blob.head_blob, name)
            return True
        except blob.BlobNotFoundError:
            return False

    def size(self, name):
        if self._use_local_storage():
            return self._local_storage.size(name)
        from vercel.blob import sync as blob

        return self._call_blob(blob.head_blob, name).size

    def url(self, name):
        if self._use_local_storage():
            return self._local_storage.url(name)
        if self.access == "private":
            return reverse("private_media_file", kwargs={"storage_path": name})
        from vercel.blob import sync as blob

        return self._call_blob(blob.head_blob, name).url


@deconstructible
class PrivateVercelBlobStorage(VercelBlobStorage):
    def __init__(self):
        super().__init__(access="private", store_env="BLOD_STORE_ID")


@deconstructible
class PublicVercelBlobStorage(VercelBlobStorage):
    def __init__(self):
        super().__init__(access="public", store_env="ZENOBE_STORE_ID")
