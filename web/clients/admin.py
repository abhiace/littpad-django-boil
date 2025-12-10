from django.contrib import admin, messages
from django.contrib.auth import get_user_model
from unfold.admin import ModelAdmin as UnfoldModelAdmin
from django_tenants.admin import TenantAdminMixin
from .models import Client, Domain, WorkerToken, WorkerTokenScope
# Register your models here.
from django.db import connection, transaction
from django_tenants.utils import schema_context, get_tenant_model, tenant_context
from django.conf import settings
from django import forms
from django.utils import timezone
from datetime import timedelta
import jwt
from uuid import uuid4
import os
import logging

logger = logging.getLogger(__name__)

Tenant = get_tenant_model()
User = get_user_model()

def _is_ops_schema() -> bool:
    return connection.schema_name in settings.SUPERUSER_ADMIN_SCHEMA

@admin.register(Client)
class ClientAdmin(UnfoldModelAdmin, TenantAdminMixin):
    list_display = ('name', 'schema_name', 'created_on','is_active')


    # IMPORTANT: read from public
    def get_queryset(self, request):
        if not _is_ops_schema():
            return Tenant.objects.none()
        with schema_context("public"):
            # Build & EVALUATE inside public, then re-bind to a "frozen" queryset.
            # Admin later re-evaluates; to avoid schema drift, we copy pks.
            pks = list(Tenant.objects.values_list("pk", flat=True))
        # Re-open in public again when actually rendered:
        with schema_context("public"):
            return Tenant.objects.filter(pk__in=pks)

    # Create / update in public
    @transaction.atomic
    def save_model(self, request, obj, form, change):
        print("Save called!!!!!")
        if not _is_ops_schema():
            messages.error(request, "Not allowed outside ops.")
            return
        with schema_context("public"):
            # If change=True, obj.pk refers to a public-row pk from get_queryset.
            # Re-fetch in public to be safe.
            if change:
                db_obj = Tenant.objects.select_for_update().get(pk=obj.pk)
                # copy editable fields
                db_obj.name = obj.name
                db_obj.is_active = obj.is_active  # Copy is_active field
                # any other fields you expose on Client
                db_obj.save()  # no schema change unless schema_name changed
            else:
                # New tenant creation: requires required fields your model enforces
                # Set default api_key_hash value
                default_api_key_hash = "pbkdf2_sha256$1000000$UN3TXLJu7wlFbkbTtTjVKJ$XIQUfTPNq2UnPwhXhENcZ8XS46cIuftz3JK4Lgd+ebw="
                
                db_obj = Tenant(
                    schema_name=obj.schema_name,
                    name=obj.name,
                    is_active=obj.is_active,
                    api_key_hash=default_api_key_hash,
                    # set any required flags: paid_until, on_trial, etc.
                    # auto_create_schema=True on your Tenant model will create schema + run tenant migrations
                )
                db_obj.save()  # creates schema & runs tenant migrations if configured

                # Create a primary domain too (adjust to your fields)
                Domain.objects.create(
                    domain=obj.schema_name+".tarqdhara.ai",
                    tenant=db_obj,
                    is_primary=True,
                )
                
                # Create default superuser in the tenant schema
                superadmin_password = os.getenv("DEFAULT_SUPERADMIN_PASSWORD", "Charce@12345")
                superadmin_username = "superadmin"
                superadmin_email = f"{superadmin_username}@{obj.schema_name}"
                
                with tenant_context(db_obj):
                    # Check if user already exists
                    if not User.objects.filter(username=superadmin_email).exists():
                        User.objects.create_user(
                            username=superadmin_username,
                            email=superadmin_email,
                            password=superadmin_password,
                            is_staff=True,
                            is_superuser=True,
                        )
                
                # Add new client to existing worker token (id=4)
                try:
                    with schema_context("public"):
                        common_token = WorkerToken.objects.get(pk=4)
                        # Check if scope already exists
                        if not WorkerTokenScope.objects.filter(worker_token=common_token, tenant=db_obj).exists():
                            WorkerTokenScope.objects.create(
                                worker_token=common_token,
                                tenant=db_obj,
                            )
                except WorkerToken.DoesNotExist:
                    # Token id=4 doesn't exist, log warning but don't fail
                    logger.warning("Worker token with id=4 does not exist. Skipping adding client to common token.")
                
                # Fire task to refresh tenant map in all celery workers
                trigger_refresh_tenant_map()
                
        messages.success(request, f"Client {obj.schema_name} and the superadmin account - superadmin@{obj.schema_name} has been created. Use the default password configured to login to this user.")

    # Delete in public (and drop schema)
    @transaction.atomic
    def delete_model(self, request, obj):
        if not _is_ops_schema():
            messages.error(request, "Not allowed outside ops.")
            return
        with schema_context("public"):
            t = Tenant.objects.select_for_update().get(pk=obj.pk)
            # If your TenantMixin uses auto_drop_schema=True, normal delete() will drop the schema.
            # If not, many versions allow force_drop=True:
            try:
                t.delete()  # or: t.delete(force_drop=True)
            except TypeError:
                # backward compat
                t.delete()
        messages.success(request, f"Tenant '{obj.schema_name}' deleted (schema dropped).")


class WorkerTokenAdminForm(forms.ModelForm):
    tenants = forms.ModelMultipleChoiceField(
        queryset=Client.objects.none(),
        required=True,
        help_text="Tenants this token will allow access to.",
    )

    class Meta:
        model = WorkerToken
        fields = ("description", "is_active", "expires_at", "tenants")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        with schema_context("public"):
            self.fields["tenants"].queryset = Client.objects.all().order_by("name")

        if self.instance and self.instance.pk:
            with schema_context("public"):
                self.fields["tenants"].initial = list(
                    self.instance.scopes.values_list("tenant_id", flat=True)
                )
            self.fields["expires_at"].disabled = True
        else:
            self.fields["expires_at"].initial = timezone.now() + timedelta(days=30)

    def clean_expires_at(self):
        value = self.cleaned_data["expires_at"]
        if value <= timezone.now():
            raise forms.ValidationError("Expiry must be in the future.")
        return value


@admin.register(WorkerToken)
class WorkerTokenAdmin(UnfoldModelAdmin, TenantAdminMixin):
    form = WorkerTokenAdminForm
    list_display = (
        "id",
        "description",
        "is_active",
        "issued_at",
        "expires_at",
        "issued_by_label",
        "last_accessed",
    )
    readonly_fields = (
        "token_value",
        "issued_at",
        "issued_by_label",
        "issued_by_identifier",
        "issuer_ip",
        "last_accessed",
        "last_accessed_ip",
    )
    fieldsets = (
        (None, {"fields": ("description", "is_active", "expires_at", "tenants")}),
        (
            "Token details",
            {
                "fields": (
                    "token_value",
                    "issued_at",
                    "issued_by_label",
                    "issued_by_identifier",
                    "issuer_ip",
                    "last_accessed",
                    "last_accessed_ip",
                )
            },
        ),
    )

    def get_queryset(self, request):
        if not _is_ops_schema():
            return WorkerToken.objects.none()
        with schema_context("public"):
            pks = list(WorkerToken.objects.values_list("pk", flat=True))
        with schema_context("public"):
            return (
                WorkerToken.objects.filter(pk__in=pks)
                .prefetch_related("scopes__tenant")
            )

    def _generate_token_value(self, obj: WorkerToken, tenants: list[Client]) -> str:
        issued_at = obj.issued_at or timezone.now()
        payload = {
            "sub": "worker-token",
            "token_id": str(uuid4()),
            "iat": int(issued_at.timestamp()),
            "exp": int(obj.expires_at.timestamp()),
        }
        algorithm = getattr(settings, "JWT_ALGORITHM", "HS256")
        encoded = jwt.encode(payload, settings.SECRET_KEY, algorithm=algorithm)
        return encoded if isinstance(encoded, str) else encoded.decode("utf-8")

    @transaction.atomic
    def save_model(self, request, obj, form, change):
        if not _is_ops_schema():
            messages.error(request, "Not allowed outside ops.")
            return

        with schema_context("public"):
            if change:
                db_obj = WorkerToken.objects.select_for_update().get(pk=obj.pk)
                db_obj.description = obj.description
                db_obj.is_active = obj.is_active
                db_obj.save(update_fields=["description", "is_active"])
                form.instance = db_obj
            else:
                if request.user.is_authenticated:
                    obj.issued_by_identifier = str(request.user.pk)
                    obj.issued_by_label = request.user.get_username()
                obj.issuer_ip = request.META.get("REMOTE_ADDR")
                obj.token_value = str(uuid4())
                obj.save()
                form.instance = obj

    @transaction.atomic
    def save_related(self, request, form, formsets, change):
        if not _is_ops_schema():
            return

        tenants = form.cleaned_data.get("tenants") or []

        with schema_context("public"):
            super().save_related(request, form, formsets, change)
            token_obj: WorkerToken = form.instance

            current_ids = set(
                token_obj.scopes.values_list("tenant_id", flat=True)
            )
            new_ids = {tenant.pk for tenant in tenants}

            remove_ids = current_ids - new_ids
            if remove_ids:
                WorkerTokenScope.objects.filter(
                    worker_token=token_obj,
                    tenant_id__in=list(remove_ids),
                ).delete()

            add_tenants = [tenant for tenant in tenants if tenant.pk not in current_ids]
            WorkerTokenScope.objects.bulk_create(
                [
                    WorkerTokenScope(worker_token=token_obj, tenant=tenant)
                    for tenant in add_tenants
                ],
                ignore_conflicts=True,
            )

            if not change:
                token_value = self._generate_token_value(token_obj, list(tenants))
                token_obj.token_value = token_value
                token_obj.save(update_fields=["token_value"], allow_token_update=True)

    def has_change_permission(self, request, obj=None):
        return super().has_change_permission(request, obj)
