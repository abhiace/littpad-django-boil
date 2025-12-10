import csv
import json
from collections import OrderedDict
from decimal import Decimal

from django import forms
from django.contrib import admin
from django.contrib import messages
# from django.contrib.auth import get_user_model
# from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse, HttpResponseRedirect
from django.shortcuts import get_object_or_404
from django.utils.html import format_html, format_html_join
from django.utils.translation import gettext_lazy as _
from django.urls import reverse, path
from django.template.response import TemplateResponse
from urllib.parse import urlencode
from django.db import models
from django.views.generic import TemplateView
from unfold.admin import ModelAdmin as UnfoldModelAdmin
from unfold.contrib.filters.admin import RangeDateFilter, RangeDateTimeFilter
from unfold.views import UnfoldModelAdminViewMixin

from simple_history.admin import SimpleHistoryAdmin
from import_export.admin import ImportExportModelAdmin
from unfold.contrib.import_export.forms import ExportForm, ImportForm, SelectableFieldsExportForm

from django.forms import BaseModelFormSet

from .widgets import AzureDirectUploadWidget


from unfold.widgets import (
    UnfoldAdminSelectWidget,
    UnfoldAdminTextInputWidget,
)

from django_celery_beat.models import (
    ClockedSchedule,
    CrontabSchedule,
    IntervalSchedule,
    PeriodicTask,
    SolarSchedule,
)
from django_celery_beat.admin import ClockedScheduleAdmin as BaseClockedScheduleAdmin
from django_celery_beat.admin import CrontabScheduleAdmin as BaseCrontabScheduleAdmin
from django_celery_beat.admin import PeriodicTaskAdmin as BasePeriodicTaskAdmin
from django_celery_beat.admin import PeriodicTaskForm, TaskSelectWidget

from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.admin import GroupAdmin as BaseGroupAdmin
from django.contrib.auth.models import User, Group
from django.contrib.admin.widgets import RelatedFieldWidgetWrapper

from unfold.forms import AdminPasswordChangeForm, UserChangeForm, UserCreationForm
from unfold.admin import ModelAdmin


admin.site.unregister(User)
admin.site.unregister(Group)


@admin.register(User)
class UserAdmin(BaseUserAdmin, ModelAdmin):
    # Forms loaded from `unfold.forms`
    form = UserChangeForm
    add_form = UserCreationForm
    change_password_form = AdminPasswordChangeForm
    
    def save_model(self, request, obj, form, change):
        # Set is_staff=True by default for new users
        if not change:
            obj.is_staff = True
        super().save_model(request, obj, form, change)


@admin.register(Group)
class GroupAdmin(BaseGroupAdmin, ModelAdmin):
    pass

admin.site.unregister(PeriodicTask)
admin.site.unregister(IntervalSchedule)
admin.site.unregister(CrontabSchedule)
admin.site.unregister(SolarSchedule)
admin.site.unregister(ClockedSchedule)


class AzureDirectUploadAdminMixin:
    """Attach the Azure direct upload widget to configured file/image fields."""

    azure_upload_field_names: tuple[str, ...] = ()
    azure_upload_field_attrs: dict[str, dict[str, str]] = {}
    azure_upload_default_prefix = ""

    def get_azure_upload_prefix(self, request, db_field: models.Field) -> str:
        return self.azure_upload_default_prefix

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        formfield = super().formfield_for_dbfield(db_field, request, **kwargs)
        if formfield is None:
            return formfield

        should_wrap = db_field.name in self.azure_upload_field_names or (
            not self.azure_upload_field_names and isinstance(db_field, (models.FileField, models.ImageField))
        )
        if not should_wrap:
            return formfield

        prefix = self.get_azure_upload_prefix(request, db_field) or ""
        if prefix is None:
            return formfield

        formfield.required = False
        attrs = dict(self.azure_upload_field_attrs.get(db_field.name, {}))
        formfield.widget = AzureDirectUploadWidget(upload_prefix=prefix, attrs=attrs or None)
        return formfield
