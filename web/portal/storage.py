import os
import uuid
from datetime import datetime, timedelta
from functools import lru_cache
from typing import Optional
from urllib.parse import urlparse

from django.conf import settings
from django.core.files.storage import default_storage
from django.utils import timezone

try:
    from storages.backends.s3boto3 import S3Boto3Storage  # type: ignore
except ImportError:  # pragma: no cover - optional dependency
    S3Boto3Storage = None

try:  # pragma: no cover - optional dependency
    from azure.storage.blob import BlobSasPermissions, generate_blob_sas  # type: ignore
except ImportError:  # pragma: no cover
    BlobSasPermissions = None
    generate_blob_sas = None

_DEFAULT_UPLOAD_PREFIX = "uploads"


def build_blob_path(filename: str, prefix: Optional[str] = None) -> str:
    """Generate a container-relative blob path using date-based folders."""
    prefix = (prefix or _DEFAULT_UPLOAD_PREFIX).strip("/")
    _, ext = os.path.splitext(filename or "")
    date_prefix = datetime.utcnow().strftime("%Y/%m/%d")
    random_part = uuid.uuid4().hex
    parts = [p for p in (prefix, date_prefix, f"{random_part}{ext.lower()}") if p]
    return "/".join(parts)


def _legacy_bucket() -> str:
    return getattr(settings, "AWS_STORAGE_BUCKET_NAME", "") or ""


def extract_legacy_s3_key(value: str) -> str:
    """Convert user-provided values into a legacy S3 object key."""
    if not value:
        return ""

    bucket_name = _legacy_bucket()
    value = value.strip()

    if value.startswith("s3://"):
        value = value[5:]

    parsed = urlparse(value)
    if parsed.scheme in {"http", "https"}:
        key = parsed.path.lstrip("/")
        if bucket_name and key.startswith(bucket_name + "/"):
            key = key[len(bucket_name) + 1 :]
        return key

    value = value.lstrip("/")
    if bucket_name and value.startswith(bucket_name + "/"):
        return value[len(bucket_name) + 1 :]
    return value


def _looks_like_legacy_s3(value: str) -> bool:
    if not value:
        return False
    bucket_name = _legacy_bucket()
    if value.startswith("s3://"):
        return True
    parsed = urlparse(value)
    if parsed.scheme in {"http", "https"}:
        host = parsed.netloc.lower()
        if "amazonaws.com" in host:
            return True
        if bucket_name and bucket_name.lower() in host:
            return True
        path = parsed.path.lstrip("/")
        return bucket_name and path.startswith(bucket_name + "/")
    value = value.lstrip("/")
    return bucket_name and value.startswith(bucket_name + "/")


@lru_cache(maxsize=1)
def get_legacy_s3_storage() -> Optional["S3Boto3Storage"]:
    if S3Boto3Storage is None:
        return None
    if not _legacy_bucket():
        return None
    try:
        return S3Boto3Storage()
    except Exception:  # pragma: no cover - misconfiguration
        return None


def resolve_download_url(value: Optional[str]) -> str:
    """Return a signed URL for Azure uploads with fallback for legacy S3 values."""
    if not value:
        return ""

    value = value.strip()

    if _looks_like_legacy_s3(value):
        storage = get_legacy_s3_storage()
        if storage is not None:
            key = extract_legacy_s3_key(value)
            if key:
                try:
                    return storage.url(key)
                except Exception:  # pragma: no cover - transient S3 failure
                    return value
        return value

    normalized_blob = normalize_blob_reference(value)
    azure_signed = _generate_azure_read_url(normalized_blob)
    if azure_signed:
        return azure_signed

    if value.startswith("http://") or value.startswith("https://"):
        return value

    try:
        return default_storage.url(value)
    except Exception:  # pragma: no cover - fallback when storage misconfigured
        media_url = getattr(settings, "MEDIA_URL", "")
        if media_url:
            return media_url.rstrip("/") + "/" + value.lstrip("/")
        return value


def normalize_blob_reference(value: Optional[str]) -> str:
    """Return a container-relative path for Azure uploads or legacy keys."""
    if not value:
        return ""

    value = value.strip()

    if _looks_like_legacy_s3(value):
        return extract_legacy_s3_key(value)

    parsed = urlparse(value)
    if parsed.scheme in {"http", "https"}:
        candidate = parsed.path.lstrip("/")
        container = getattr(settings, "AZURE_CONTAINER", "") or ""
        if container and candidate.startswith(container + "/"):
            candidate = candidate[len(container) + 1 :]
        return candidate or value

    value = value.lstrip("/")
    container = getattr(settings, "AZURE_CONTAINER", "") or ""
    if container and value.startswith(container + "/"):
        return value[len(container) + 1 :]
    return value


def _generate_azure_read_url(blob_path: str) -> Optional[str]:
    if not blob_path:
        return None

    if BlobSasPermissions is None or generate_blob_sas is None:
        return None

    account_name = getattr(settings, "AZURE_ACCOUNT_NAME", "")
    account_key = getattr(settings, "AZURE_ACCOUNT_KEY", "")
    container = getattr(settings, "AZURE_CONTAINER", "")

    if not account_name or not account_key or not container:
        return None

    expiry_seconds = int(getattr(settings, "AZURE_URL_EXPIRATION_SECS", 3600))
    expiry = timezone.now() + timedelta(seconds=max(60, min(expiry_seconds, 24 * 3600)))

    try:
        sas_token = generate_blob_sas(
            account_name=account_name,
            container_name=container,
            blob_name=blob_path,
            account_key=account_key,
            permission=BlobSasPermissions(read=True),
            expiry=expiry,
        )
    except Exception:  # pragma: no cover - misconfiguration
        return None

    base_url = getattr(settings, "AZURE_ACCOUNT_URL", "")
    if base_url:
        base_url = base_url.rstrip("/")
    else:
        base_url = f"https://{account_name}.blob.core.windows.net"

    return f"{base_url}/{container}/{blob_path}?{sas_token}"
