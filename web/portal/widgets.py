from typing import Optional

from django import forms
from django.urls import reverse

from .storage import resolve_download_url


class AzureDirectUploadWidget(forms.Widget):
    template_name = "admin/widgets/azure_direct_upload.html"

    def __init__(self, *, upload_prefix: Optional[str] = None, attrs=None):
        self.upload_prefix = upload_prefix or ""
        super().__init__(attrs)

    def value_from_datadict(self, data, files, name):
        return data.get(name, "")

    def get_context(self, name, value, attrs):
        attrs = attrs or {}
        attrs.setdefault("id", f"id_{name}")
        context = super().get_context(name, value, attrs)
        context["widget"].update(
            {
                "value": value or "",
                "upload_endpoint": reverse("portal_generate_blob_sas"),
                "upload_prefix": self.upload_prefix,
                "current_url": resolve_download_url(value),
            }
        )
        return context
