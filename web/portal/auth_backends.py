from __future__ import annotations

from typing import Any, Optional

from django.contrib.auth.backends import ModelBackend
from django.db import connection
from django.http import HttpRequest
from django_tenants.middleware.main import TenantMainMiddleware
from django_tenants.utils import get_tenant_model, schema_context, tenant_context


class TenantAwareModelBackend(ModelBackend):
    """
    Authenticate a user using the tenant name encoded in the username.

    Example username: `user@tenantname`
    The substring after `@` is matched against `Client.name`.
    """

    def authenticate(
        self,
        request: Optional[HttpRequest],
        username: Optional[str] = None,
        password: Optional[str] = None,
        **kwargs: Any,
    ):
        print("auth handler called!!!!")
        if username is None or password is None:
            return None

        base_username = username
        tenant_key: Optional[str] = None
        if "@" in username:
            base_username, tenant_key = username.rsplit("@", 1)
            base_username = base_username.strip()
            tenant_key = (tenant_key or "").strip()


        print("tenant key: {}".format(tenant_key))
        print("base_username key: {}".format(base_username))
        # if not tenant_key:
        #     # No tenant key provided; fall back to default behaviour.
        #     return super().authenticate(request, username=username, password=password, **kwargs)

        TenantModel = get_tenant_model()
        print(TenantModel.objects.all()[0].schema_name)
        with schema_context("public"):
            tenant = (
                TenantModel.objects.filter(schema_name=tenant_key)
                .first()
            )

        print("tenant: {}".format(tenant))
        if tenant is None:
            return None

        with tenant_context(tenant):
            user = super().authenticate(request, username=base_username, password=password, **kwargs)

        print("user post tenant context auth: {}".format(user))

        if user is not None and request is not None:
            # Preserve the tenant that authenticated the user for downstream logic.
            # print("trying to preserve: {}".format(request.tenant))
            request.tenant = tenant  # type: ignore[attr-defined]
            print("overwriting what was being preserved: {}".format(request.tenant))
            # print("overwriting what was being preserved authenticated_tenant: {}".format(request.session["authenticated_tenant"]))
            connection.set_tenant(tenant)
            TenantMainMiddleware.setup_url_routing(request)

            if hasattr(request, "session"):
                existing_schema = request.session.get("authenticated_tenant")
                if existing_schema and existing_schema != tenant.schema_name:
                    request.session.flush()
                request.session["authenticated_tenant"] = tenant.schema_name
            request._authenticated_tenant_schema = tenant.schema_name  # type: ignore[attr-defined]
        # print("returning user: {}".format(user))
        # print("user permissions {}".format(user.get_all_permissions()))
        return user
