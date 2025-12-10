import json
from datetime import timedelta
from typing import Any, Dict

from django.conf import settings
from django.contrib.admin.views.decorators import staff_member_required
from django.core.files.storage import default_storage
from django.http import HttpResponseBadRequest, JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_POST

from .storage import build_blob_path, resolve_download_url

try:
    from azure.storage.blob import BlobSasPermissions, generate_blob_sas as azure_generate_blob_sas  # type: ignore
except ImportError:  # pragma: no cover - azure optional dependency
    BlobSasPermissions = None
    azure_generate_blob_sas = None


def _load_json(request) -> Dict[str, Any]:
    try:
        payload = json.loads(request.body.decode("utf-8")) if request.body else {}
    except json.JSONDecodeError:
        return {}
    return payload


def _required_setting(name: str) -> bool:
    value = getattr(settings, name, None)
    return bool(value)


@csrf_protect
@require_POST
@staff_member_required
def generate_blob_sas(request):
    if BlobSasPermissions is None or azure_generate_blob_sas is None:
        return JsonResponse({"detail": "azure-storage-blob is not installed."}, status=500)

    if not all(
        _required_setting(option)
        for option in ("AZURE_ACCOUNT_NAME", "AZURE_ACCOUNT_KEY", "AZURE_CONTAINER")
    ):
        return JsonResponse({"detail": "Azure storage settings are incomplete."}, status=500)

    payload = _load_json(request)
    file_name = payload.get("file_name")
    content_type = payload.get("content_type") or "application/octet-stream"
    prefix = payload.get("prefix") or None

    if not file_name:
        return HttpResponseBadRequest(json.dumps({"detail": "file_name is required."}), content_type="application/json")

    blob_path = build_blob_path(file_name, prefix)

    permissions = BlobSasPermissions(write=True, create=True)
    expiry_seconds = int(getattr(settings, "AZURE_URL_EXPIRATION_SECS", 3600))
    expiry = timezone.now() + timedelta(seconds=min(expiry_seconds, 3600))

    sas_token = azure_generate_blob_sas(
        account_name=settings.AZURE_ACCOUNT_NAME,
        container_name=settings.AZURE_CONTAINER,
        blob_name=blob_path,
        account_key=settings.AZURE_ACCOUNT_KEY,
        permission=permissions,
        expiry=expiry,
        content_type=content_type,
    )

    account_url = getattr(settings, "AZURE_ACCOUNT_URL", "")
    if account_url:
        base_url = account_url.rstrip("/")
    else:
        base_url = f"https://{settings.AZURE_ACCOUNT_NAME}.blob.core.windows.net"

    upload_url = f"{base_url}/{settings.AZURE_CONTAINER}/{blob_path}?{sas_token}"

    download_url = resolve_download_url(blob_path)
    if not download_url:
        try:
            download_url = default_storage.url(blob_path)
        except Exception:  # pragma: no cover - storage misconfigured
            download_url = f"{base_url}/{settings.AZURE_CONTAINER}/{blob_path}"

    response = {
        "blob_path": blob_path,
        "upload_url": upload_url,
        "download_url": download_url,
    }

    return JsonResponse(response)
