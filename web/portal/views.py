import json
from datetime import datetime, timedelta
from functools import wraps
from typing import Any, Dict, Tuple

import jwt
from django.conf import settings
from django.http import HttpResponseNotAllowed, JsonResponse, HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.utils import timezone
from django_tenants.utils import get_tenant_model, tenant_context, schema_context

from django.db import transaction
from django.db.models import Q

from clients.models import WorkerToken

@csrf_exempt
def health(request):
    return HttpResponse("ok")

def _extract_bearer_token(request):
    auth_header = request.headers.get("Authorization") or request.META.get("HTTP_AUTHORIZATION", "")
    if not auth_header:
        return None
    parts = auth_header.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    return parts[1]


def tenant_jwt_required(view_func):
    """Validate JWT, load tenant using client_id, and run the view in that schema."""

    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        token = _extract_bearer_token(request)
        if not token:
            return JsonResponse({"detail": "Authorization header with Bearer token required."}, status=401)

        try:
            payload = jwt.decode(
                token,
                settings.SECRET_KEY,
                algorithms=[getattr(settings, "JWT_ALGORITHM", "HS256")],
                options={"verify_signature": True},
            )
        except jwt.ExpiredSignatureError:
            return JsonResponse({"detail": "Token has expired."}, status=401)
        except jwt.InvalidTokenError:
            return JsonResponse({"detail": "Invalid token."}, status=401)

        client_id = payload.get("client_id")
        if not client_id:
            return JsonResponse({"detail": "Token missing client_id."}, status=401)

        TenantModel = get_tenant_model()
        try:
            tenant = TenantModel.objects.get(schema_name=client_id)
        except TenantModel.DoesNotExist:
            return JsonResponse({"detail": "Client not found."}, status=404)

        request.jwt_payload = payload
        with tenant_context(tenant):
            return view_func(request, *args, **kwargs)

    return _wrapped


def _parse_json(request):
    try:
        data = json.loads(request.body.decode("utf-8")) if request.body else {}
    except (TypeError, json.JSONDecodeError):
        return None
    return data

def _to_number(x: Any) -> float | None:
    try:
        if x is None:
            return None
        if isinstance(x, bool):
            return 1.0 if x else 0.0
        return float(x)
    except (ValueError, TypeError):
        return None



@csrf_exempt
def obtain_tenant_token(request):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])

    data = _parse_json(request)
    if data is None:
        return JsonResponse({"detail": "Invalid JSON payload."}, status=400)

    tenant_id = data.get("tenant_id")
    api_key = data.get("api_key")

    if not tenant_id or not api_key:
        return JsonResponse({"detail": "tenant_id and api_key are required."}, status=400)

    TenantModel = get_tenant_model()
    try:
        tenant = TenantModel.objects.get(schema_name=tenant_id)
    except TenantModel.DoesNotExist:
        return JsonResponse({"detail": "Invalid tenant credentials."}, status=401)

    if not tenant.check_api_key(api_key):
        return JsonResponse({"detail": "Invalid tenant credentials."}, status=401)

    now = datetime.utcnow()
    exp_delta = getattr(settings, "JWT_EXP_DELTA_SECONDS", 3600*24*365)
    payload = {
        "client_id": tenant.schema_name,
        "iat": now,
        "exp": now + timedelta(seconds=exp_delta),
    }

    algorithm = getattr(settings, "JWT_ALGORITHM", "HS256")
    token = jwt.encode(payload, settings.SECRET_KEY, algorithm=algorithm)

    return JsonResponse({"token": token})


def _request_ip(request: Any) -> str | None:
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded:
        parts = [part.strip() for part in forwarded.split(",") if part.strip()]
        if parts:
            return parts[0]
    return request.META.get("REMOTE_ADDR")


@csrf_exempt
def bootstrap_worker(request):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])

    token_value = _extract_bearer_token(request)

    if not token_value:
        return JsonResponse({"detail": "Authorization header with Bearer token required."}, status=401)

    algorithm = getattr(settings, "JWT_ALGORITHM", "HS256")
    try:
        payload = jwt.decode(
            token_value,
            settings.SECRET_KEY,
            algorithms=[algorithm],
            options={"verify_signature": True},
        )
    except jwt.ExpiredSignatureError:
        return JsonResponse({"detail": "Token has expired."}, status=401)
    except jwt.InvalidTokenError:
        return JsonResponse({"detail": "Invalid token."}, status=401)

    now = timezone.now()
    remote_ip = _request_ip(request)

    with schema_context("public"):
        try:
            worker_token = (
                WorkerToken.objects
                .prefetch_related("scopes__tenant")
                .get(token_value=token_value)
            )
        except WorkerToken.DoesNotExist:
            return JsonResponse({"detail": "Worker token not recognised."}, status=401)

        if not worker_token.is_active:
            return JsonResponse({"detail": "Worker token inactive."}, status=403)

        if worker_token.expires_at <= now:
            return JsonResponse({"detail": "Worker token expired."}, status=401)

        scope_tenants = [scope.tenant for scope in worker_token.scopes.all()]
        scope_tenants = sorted(scope_tenants, key=lambda tenant: tenant.schema_name)

    with schema_context("public"):
        worker_token.last_accessed = now
        if remote_ip:
            worker_token.last_accessed_ip = remote_ip
        worker_token.save(update_fields=["last_accessed", "last_accessed_ip"])

    issued_utc = datetime.utcnow()
    exp_seconds = getattr(settings, "JWT_EXP_DELTA_SECONDS", 3600*24*30) # Tenant specific tokens have a max 30 day validity.
    exp_utc = issued_utc + timedelta(seconds=exp_seconds)
    algorithm = getattr(settings, "JWT_ALGORITHM", "HS256")

    tenant_tokens = []
    for tenant in scope_tenants:
        tenant_payload = {
            "client_id": tenant.schema_name,
            "iat": issued_utc,
            "exp": exp_utc,
        }
        tenant_token = jwt.encode(tenant_payload, settings.SECRET_KEY, algorithm=algorithm)
        tenant_tokens.append(
            {
                "schema_name": tenant.schema_name,
                "name": tenant.name,
                "token": tenant_token,
            }
        )

    return JsonResponse({"tokens": tenant_tokens})


@csrf_exempt
@tenant_jwt_required
def get_tenant_details(request):
    if request.method != "GET":
        return HttpResponseNotAllowed(["GET"])

    payload = getattr(request, "jwt_payload", {}) or {}
    client_id = payload.get("client_id")

    if not client_id:
        return JsonResponse({"detail": "Token missing client_id."}, status=401)

    TenantModel = get_tenant_model()
    with schema_context("public"):
        try:
            tenant = (
                TenantModel.objects
                .get(schema_name=client_id)
            )
        except TenantModel.DoesNotExist:
            return JsonResponse({"detail": "Client not found."}, status=404)

    client_data = {
        "id": tenant.id,
        "schema_name": tenant.schema_name,
        "name": tenant.name,
        "created_on": tenant.created_on.isoformat() if tenant.created_on else None,
        "is_active": tenant.is_active
    }

    return JsonResponse({"client": client_data})

