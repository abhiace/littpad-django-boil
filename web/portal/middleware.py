from __future__ import annotations

from django.db import connection
from django.db.utils import ProgrammingError, OperationalError
from django.http import HttpRequest, HttpResponse

from django_tenants.utils import get_tenant_model
from django_tenants.middleware.main import TenantMainMiddleware


class AuthenticatedTenantMiddleware(TenantMainMiddleware):
    """
    Allow the tenant schema selected during authentication to drive request routing.

    If the login flow stored a tenant schema name in the session under
    ``authenticated_tenant``, this middleware switches the connection to that
    tenant before falling back to the host-name lookup performed by the base
    middleware.
    """

    session_key = "authenticated_tenant"
    cookie_name = "authenticated_tenant"

    def _schema_from_request(self, request: HttpRequest) -> str | None:
        cookie_schema = request.COOKIES.get(self.cookie_name)
        if cookie_schema:
            return cookie_schema

        if not hasattr(request, "session"):
            return None

        try:
            return request.session.get(self.session_key)
        except (AttributeError, ProgrammingError, OperationalError):
            return None

    def _tenant_from_request(self, request: HttpRequest):
        schema_name = self._schema_from_request(request)
        if not schema_name:
            return None

        TenantModel = get_tenant_model()

        try:
            tenant = TenantModel.objects.get(schema_name=schema_name)
        except TenantModel.DoesNotExist:
            return None

        # Attach a pseudo domain for compatibility with admin links and logging.
        tenant.domain_url = getattr(tenant, "domain_url", None) or request.get_host().split(":")[0]
        return tenant

    def process_request(self, request: HttpRequest):
        connection.set_schema_to_public()

        tenant = self._tenant_from_request(request)

        if tenant is not None:
            request.tenant = tenant
            connection.set_tenant(tenant)

            # Reuse django-tenants' routing logic so PUBLIC_SCHEMA_URLCONF still works.
            self.setup_url_routing(request)
            return

        # No tenant stored in the session; keep the stock hostname behaviour.
        return super().process_request(request)


class TenantCookieMiddleware:
    cookie_name = "authenticated_tenant"
    session_key = "authenticated_tenant"

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request: HttpRequest):
        response: HttpResponse = self.get_response(request)

        schema_name = getattr(request, "_authenticated_tenant_schema", None)
        if not schema_name and hasattr(request, "session"):
            try:
                schema_name = request.session.get(self.session_key)
            except (AttributeError, ProgrammingError, OperationalError):
                schema_name = None

        if schema_name:
            response.set_cookie(
                self.cookie_name,
                schema_name,
                httponly=True,
                samesite="Lax",
            )

        return response
