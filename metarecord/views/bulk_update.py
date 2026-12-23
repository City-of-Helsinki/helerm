from copy import deepcopy

from django.core.exceptions import ObjectDoesNotExist, PermissionDenied, ValidationError
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from metarecord.models import Function
from metarecord.models.bulk_update import BulkUpdate
from metarecord.models.predefined_attributes import (
    HIDDEN_ATTRIBUTE_IDENTIFIERS,
    SYSTEM_FIELD_IDENTIFIERS,
)


def _remove_hidden_attributes(changes):
    for change in changes.values():
        if not isinstance(change, dict):
            continue

        attributes = change.get("attributes")
        if isinstance(attributes, dict):
            change["attributes"] = {
                identifier: value
                for identifier, value in attributes.items()
                if identifier not in HIDDEN_ATTRIBUTE_IDENTIFIERS
            }

        for child_name in ("phases", "actions", "records"):
            children = change.get(child_name)
            if isinstance(children, dict):
                _remove_hidden_attributes(children)


def _find_system_field(changes):
    for change in changes.values():
        if not isinstance(change, dict):
            continue

        attributes = change.get("attributes")
        if isinstance(attributes, dict):
            for identifier in SYSTEM_FIELD_IDENTIFIERS:
                if identifier in attributes:
                    return identifier

        for child_name in ("phases", "actions", "records"):
            children = change.get(child_name)
            if isinstance(children, dict):
                identifier = _find_system_field(children)
                if identifier:
                    return identifier

    return None


def include_approved(request):
    """
    Convert 'include_approved' GET parameter value to boolean.
    Accept 'true' and 'True' as valid values.
    """
    query_param_value = request.GET.get("include_approved")
    return query_param_value in ["true", "True"]


class BulkUpdateSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(format="hex", read_only=True)
    changes = serializers.DictField(required=False)
    is_approved = serializers.BooleanField(read_only=True)
    modified_by = serializers.SerializerMethodField()
    approved_by = serializers.SerializerMethodField()

    class Meta:
        model = BulkUpdate
        ordering = ("created_at",)
        exclude = ("created_by",)

    def validate_changes(self, changes):
        identifier = _find_system_field(changes)
        if identifier:
            raise serializers.ValidationError(
                _("System field %(field)s cannot be changed in bulk updates.")
                % {"field": identifier}
            )

        return changes

    def get_fields(self):
        fields = super().get_fields()

        if "request" not in self._context:
            return fields

        user = self._context["request"].user

        if not user.has_perm(Function.CAN_VIEW_MODIFIED_BY):
            del fields["modified_by"]
            del fields["approved_by"]

        return fields

    def get_approved_by(self, obj):
        user = self.context["request"].user

        if user.has_perm(Function.CAN_VIEW_MODIFIED_BY):
            return obj._approved_by or None

        return None

    def get_modified_by(self, obj):
        user = self.context["request"].user

        if user.has_perm(Function.CAN_VIEW_MODIFIED_BY):
            return obj._modified_by or None

        return None

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        request = self.context.get("request")

        if request and not request.user.is_authenticated:
            changes = deepcopy(representation["changes"])
            _remove_hidden_attributes(changes)
            representation["changes"] = changes

        return representation

    def create(self, validated_data):
        user = self.context["request"].user

        if not user.has_perm(BulkUpdate.CAN_ADD):
            raise PermissionDenied(_("No permission to create bulk update"))

        user_data = {"created_by": user, "modified_by": user}
        validated_data.update(user_data)

        return super().create(validated_data)

    def update(self, instance, validated_data):
        user = self.context["request"].user

        if not user.has_perm(BulkUpdate.CAN_CHANGE):
            raise PermissionDenied(_("No permission to update bulk update"))

        user_data = {"modified_by": user}
        validated_data.update(user_data)

        return super().update(instance, validated_data)


class BulkUpdateViewSet(viewsets.ModelViewSet):
    queryset = (
        BulkUpdate.objects.all().prefetch_related("functions").order_by("created_at")
    )
    serializer_class = BulkUpdateSerializer
    lookup_field = "pk"

    def get_queryset(self):
        queryset = self.queryset

        if not include_approved(self.request):
            queryset = queryset.exclude(is_approved=True)

        return queryset

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        user = request.user

        if not user.has_perm("metarecord.delete_bulkupdate"):
            raise PermissionDenied(_("No permission to delete bulk update"))

        instance.delete()

        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        user = request.user
        instance = self.get_object()

        try:
            instance.approve(user)
        except (ObjectDoesNotExist, ValidationError) as e:
            return Response(status=status.HTTP_400_BAD_REQUEST, data={"errors": e})

        return Response(status=status.HTTP_200_OK)
