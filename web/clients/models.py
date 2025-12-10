from django.contrib.auth.hashers import check_password, make_password
from django.core.exceptions import ValidationError
from django.db import models
from django_tenants.models import DomainMixin, TenantMixin
from django.utils.translation import gettext_lazy as _
from simple_history.models import HistoricalRecords

class Client(TenantMixin):
    
    name = models.CharField(max_length=120)
    auto_create_schema = True  # create schema + run tenant migrations on save
    created_on = models.DateField(auto_now_add=True)
    api_key_hash = models.CharField(max_length=128, blank=True)
    is_active = models.BooleanField(default=True)

    def __str__(self) -> str:
        return f"{self.name}"

    def set_api_key(self, raw_key: str) -> None:
        self.api_key_hash = make_password(raw_key)

    def check_api_key(self, raw_key: str) -> bool:
        if not self.api_key_hash:
            return False
        return check_password(raw_key, self.api_key_hash)


class Domain(DomainMixin):
    # domain field provided by mixin (e.g., acme.example.com)
    pass


class WorkerToken(models.Model):
    token_value = models.TextField(
        unique=True,
        editable=False,
        help_text=_("Immutable worker token presented by the worker."),
    )
    description = models.CharField(
        max_length=255,
        blank=True,
        help_text=_("Optional label to help identify the token."),
    )
    is_active = models.BooleanField(default=True)
    issued_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    issued_by_identifier = models.CharField(
        max_length=64,
        blank=True,
        help_text=_("Identifier of the user who issued the token."),
    )
    issued_by_label = models.CharField(
        max_length=255,
        blank=True,
        help_text=_("Display label (username/email) for the issuing user."),
    )
    issuer_ip = models.GenericIPAddressField(null=True, blank=True)
    last_accessed = models.DateTimeField(null=True, blank=True)
    last_accessed_ip = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        verbose_name = _("Worker token")
        verbose_name_plural = _("Worker tokens")
        ordering = ("-issued_at",)

    def __str__(self) -> str:
        return self.description or f"WorkerToken {self.pk}"

    def save(self, *args, **kwargs):
        allow_token_update = kwargs.pop("allow_token_update", False)
        if self.pk:
            original = WorkerToken.objects.get(pk=self.pk)
            if self.token_value != original.token_value and not allow_token_update:
                raise ValidationError(_("Token value cannot be modified once created."))
            if self.expires_at != original.expires_at:
                raise ValidationError(_("Expiry cannot be modified once created."))
        super().save(*args, **kwargs)


class WorkerTokenScope(models.Model):
    worker_token = models.ForeignKey(
        WorkerToken,
        related_name="scopes",
        on_delete=models.CASCADE,
    )
    tenant = models.ForeignKey(
        Client,
        related_name="worker_token_scopes",
        on_delete=models.CASCADE,
    )

    class Meta:
        unique_together = ("worker_token", "tenant")
        verbose_name = _("Worker token scope")
        verbose_name_plural = _("Worker token scopes")

    def __str__(self) -> str:
        return f"{self.worker_token_id} -> {self.tenant.schema_name}"
