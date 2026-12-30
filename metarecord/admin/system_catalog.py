from django import forms
from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.db.models import IntegerField, Max
from django.db.models.functions import Cast, Substr

from metarecord.models import SystemCatalogEntry

MAX_KEY_GENERATION_ATTEMPTS = 2


class SystemCatalogEntryForm(forms.ModelForm):
    class Meta:
        model = SystemCatalogEntry
        fields = ("name", "logical_name", "state")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance._state.adding or (
            self.instance.source == SystemCatalogEntry.Source.MANUAL
        ):
            self.fields["logical_name"].required = True
        if (
            not self.instance._state.adding
            and self.instance.source == SystemCatalogEntry.Source.MANUAL
        ):
            self.fields["state"].choices = (
                (
                    SystemCatalogEntry.State.IN_USE,
                    SystemCatalogEntry.State.IN_USE.label,
                ),
                (
                    SystemCatalogEntry.State.RETIRED,
                    SystemCatalogEntry.State.RETIRED.label,
                ),
            )


@admin.register(SystemCatalogEntry)
class SystemCatalogEntryAdmin(admin.ModelAdmin):
    form = SystemCatalogEntryForm
    list_display = ("key", "name", "logical_name", "source", "state")
    list_filter = ("source", "state")
    search_fields = ("key", "name", "logical_name", "alias")

    def get_fields(self, request, obj=None):
        if obj is None:
            return ("name", "logical_name")
        return super().get_fields(request, obj)

    def has_view_permission(self, request, obj=None):
        opts = self.opts
        return request.user.is_superuser or request.user.has_perm(
            f"{opts.app_label}.change_{opts.model_name}"
        )

    def has_change_permission(self, request, obj=None):
        if obj is not None and obj.source != SystemCatalogEntry.Source.MANUAL:
            return False
        return super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return False

    def get_readonly_fields(self, request, obj=None):
        if obj is not None:
            if obj.source == SystemCatalogEntry.Source.SERVICENOW:
                return tuple(field.name for field in self.opts.fields)
            else:
                return (
                    *super().get_readonly_fields(request, obj),
                    "key",
                    "source",
                    "alias",
                    "created_at",
                    "modified_at",
                )
        return super().get_readonly_fields(request, obj)

    def save_model(self, request, obj, form, change):
        if change:
            return super().save_model(request, obj, form, change)

        obj.source = SystemCatalogEntry.Source.MANUAL
        obj.alias = ""
        obj.state = SystemCatalogEntry.State.IN_USE

        last_error = None
        for _ in range(MAX_KEY_GENERATION_ATTEMPTS):
            obj.key = self._next_manual_key()
            try:
                with transaction.atomic():
                    return super().save_model(request, obj, form, change)
            except IntegrityError as error:
                last_error = error

        raise IntegrityError(
            f"Could not save a manual system catalog entry after "
            f"{MAX_KEY_GENERATION_ATTEMPTS} attempts."
        ) from last_error

    def response_add(self, request, obj, post_url_continue=None):
        if obj.source == SystemCatalogEntry.Source.MANUAL:
            matches = SystemCatalogEntry.objects.filter(
                source=SystemCatalogEntry.Source.SERVICENOW,
                name__iexact=obj.name,
            ).values_list("key", "name")
            matching_names = ", ".join(f"{key} ({name})" for key, name in matches)
            if matching_names:
                self.message_user(
                    request,
                    "ServiceNow entries with the same name (ignoring case): "
                    f"{matching_names}",
                    level=messages.WARNING,
                )
        return super().response_add(request, obj, post_url_continue)

    def _next_manual_key(self):
        highest_number = (
            SystemCatalogEntry.objects.filter(
                source=SystemCatalogEntry.Source.MANUAL,
                key__startswith="TOJ-",
            )
            .annotate(key_number=Cast(Substr("key", 5), IntegerField()))
            .aggregate(max_number=Max("key_number"))["max_number"]
            or 0
        )
        return f"TOJ-{highest_number + 1:04d}"

    def change_view(self, request, object_id, form_url="", extra_context=None):
        obj = self.get_object(request, object_id)
        if (
            obj is not None
            and obj.source == SystemCatalogEntry.Source.SERVICENOW
            and request.method == "POST"
        ):
            raise PermissionDenied
        return super().change_view(request, object_id, form_url, extra_context)
