from django.contrib import admin
from django.core.exceptions import PermissionDenied

from metarecord.models import SystemCatalogEntry


@admin.register(SystemCatalogEntry)
class SystemCatalogEntryAdmin(admin.ModelAdmin):
    list_display = ("key", "name", "logical_name", "source", "state")
    list_filter = ("source", "state")
    search_fields = ("key", "name", "logical_name", "alias")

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
        if obj is not None and obj.source == SystemCatalogEntry.Source.SERVICENOW:
            return tuple(field.name for field in self.opts.fields)
        return super().get_readonly_fields(request, obj)

    def change_view(self, request, object_id, form_url="", extra_context=None):
        obj = self.get_object(request, object_id)
        if (
            obj is not None
            and obj.source == SystemCatalogEntry.Source.SERVICENOW
            and request.method == "POST"
        ):
            raise PermissionDenied
        return super().change_view(request, object_id, form_url, extra_context)
