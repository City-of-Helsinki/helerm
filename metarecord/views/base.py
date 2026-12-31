from collections import defaultdict
from collections.abc import Iterable

from django.utils.translation import gettext_lazy as _
from rest_framework import exceptions, serializers

from metarecord.models import Attribute, Classification, StructuralElement
from metarecord.models.predefined_attributes import (
    KEYWORD_MAX_LENGTH,
    REDUCED_ATTRIBUTE_IDENTIFIERS,
    REMOVED_ATTRIBUTE_IDENTIFIERS,
    SYSTEM_FIELD_IDENTIFIERS,
    get_public_system_field_value,
)

REQUIRED_ATTRIBUTE_ERROR_MESSAGE = _("This attribute is required.")
SYSTEM_FIELD_PROPERTIES = frozenset({"key", "name", "logical_name"})


def _validate_system_field_lengths(value):
    systems = value if isinstance(value, list) else [value]
    for system in systems:
        if isinstance(system, dict):
            for property_name in ("name", "logical_name", "key"):
                property_value = system.get(property_name)
                if (
                    isinstance(property_value, str)
                    and len(property_value) > KEYWORD_MAX_LENGTH
                ):
                    return _(
                        "System %(property_name)s must not exceed "
                        "%(max_length)s characters."
                    ) % {
                        "property_name": property_name,
                        "max_length": KEYWORD_MAX_LENGTH,
                    }

    return None


def _validate_system_field_value(value):
    if not isinstance(value, list) or not value:
        return _("Value must be a non-empty list.")

    for system in value:
        if not isinstance(system, dict):
            return _("Each list item must be an object.")
        if set(system) != SYSTEM_FIELD_PROPERTIES:
            return _(
                'Each object must contain exactly "key", "name" and "logical_name".'
            )
        if any(
            not isinstance(system[property_name], str)
            for property_name in SYSTEM_FIELD_PROPERTIES
        ):
            return _("Each system property must be text.")
        if not system["key"]:
            return _("System key must not be empty.")
        if not system["name"]:
            return _("System name must not be empty.")

    return _validate_system_field_lengths(value)


class BaseModelSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(read_only=True, format="hex")


class ClassificationRelationSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="uuid", format="hex", read_only=True)
    version = serializers.IntegerField(min_value=1, read_only=True)

    class Meta:
        model = Classification
        fields = ("id", "version")

    def to_internal_value(self, data):
        return Classification.objects.get(uuid=data["id"], version=data["version"])


class StructuralElementSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="uuid", format="hex", read_only=True)
    # TODO: This DictFields child should allow only strings or array of strings.
    attributes = serializers.DictField(required=False)

    class Meta:
        ordering = ("index",)
        exclude = ("uuid", "created_by", "_created_by", "_modified_by")

    def to_representation(self, obj):
        ret = super().to_representation(obj)
        user = self.context["request"].user
        if not user.is_authenticated and (attributes := ret.get("attributes", {})):
            for identifier in REMOVED_ATTRIBUTE_IDENTIFIERS:
                attributes.pop(identifier, None)

            for identifier in REDUCED_ATTRIBUTE_IDENTIFIERS:
                if identifier not in attributes:
                    continue
                public_value = get_public_system_field_value(attributes[identifier])
                if public_value is None:
                    attributes.pop(identifier)
                else:
                    attributes[identifier] = public_value

        return ret

    def get_fields(self):
        fields = super().get_fields()

        if "request" not in self._context:
            return fields

        request = self._context["request"]

        fields = {
            field_name: field
            for field_name, field in fields.items()
            if field_name != "modified_by"
            or StructuralElement.can_view_modified_by(request.user)
        }

        return fields

    def validate_attributes(self, attrs):
        # on PATCH requests we don't need to validate sent attributes,
        # they are ignored anyway
        if self.context["view"].action == "partial_update":
            return attrs

        errors = Attribute.check_identifiers(attrs.keys())
        if errors:
            raise exceptions.ValidationError(errors)

        system_field_errors = {}
        for identifier in SYSTEM_FIELD_IDENTIFIERS:
            if identifier not in attrs:
                continue
            error = _validate_system_field_lengths(attrs[identifier])
            if error is not None:
                system_field_errors[identifier] = [error]

        if system_field_errors:
            raise exceptions.ValidationError(system_field_errors)

        return attrs

    def get_valid_attribute_dict(self):
        if not hasattr(self, "_valid_attribute_dict"):
            self._valid_attribute_dict = {
                attr.identifier: attr for attr in Attribute.objects.all()
            }
        return self._valid_attribute_dict

    def get_attribute_validation_errors(self, instance, recursive=True):  # noqa: C901
        """
        Check allowed and required attributes, and verify choice attributes have valid
        values.

        With recursive=True get validation errors from all child StructuralElement
        objects as well.

        :return: validation error dict
        """
        all_errors = {}
        attribute_errors = defaultdict(list)
        disallowed_attributes = set()
        valid_attribute_dict = self.get_valid_attribute_dict()
        required_attributes = instance.get_required_attributes()
        multivalued_attributes = instance.get_multivalued_attributes()
        allow_values_outside_choices_attributes = (
            instance.get_allow_values_outside_choices_attributes()
        )

        # add conditionally required attributes to required attributes set
        for (
            attribute,
            condition,
        ) in instance.get_conditionally_required_attributes().items():
            condition_attribute, value = next(iter(condition.items()))

            if isinstance(value, str) or not isinstance(value, Iterable):
                value = (value,)

            if (
                condition_attribute in instance.attributes
                and instance.attributes[condition_attribute] in value
            ):
                required_attributes.add(attribute)
            else:
                disallowed_attributes.add(attribute)

        # conditionally disallowed attributes
        for (
            attribute,
            condition,
        ) in instance.get_conditionally_disallowed_attributes().items():
            condition_attribute, value = next(iter(condition.items()))

            if isinstance(value, str) or not isinstance(value, Iterable):
                value = (value,)

            if (
                condition_attribute in instance.attributes
                and instance.attributes[condition_attribute] in value
            ):
                disallowed_attributes.add(attribute)

        required_attributes = (
            required_attributes & valid_attribute_dict.keys()
        ) - disallowed_attributes

        for attribute in required_attributes:
            if attribute not in instance.attributes.keys():
                attribute_errors[attribute].append(REQUIRED_ATTRIBUTE_ERROR_MESSAGE)

        for attribute, value in instance.attributes.items():
            if attribute not in valid_attribute_dict:
                attribute_errors[attribute].append(_("Invalid attribute."))
                continue

            if (
                not instance.is_attribute_allowed(attribute)
                or attribute in disallowed_attributes
            ):
                attribute_errors[attribute].append(_("This attribute isn't allowed."))
                continue

            if attribute in SYSTEM_FIELD_IDENTIFIERS:
                error = _validate_system_field_value(value)
                if error is not None:
                    attribute_errors[attribute].append(error)
                continue

            if isinstance(value, list) and attribute not in multivalued_attributes:
                attribute_errors[attribute].append(
                    _("This attribute does not allow multiple values.")
                )
                continue

            if not isinstance(value, list):
                value = [value]

            attribute_obj = valid_attribute_dict[attribute]
            if attribute_obj.is_free_text():
                for one_value in value:
                    if not isinstance(one_value, str):
                        attribute_errors[attribute].append(_("Value must be a string."))
                continue

            for one_value in value:
                allowed_values = attribute_obj.values.values_list("value", flat=True)
                if (
                    one_value not in allowed_values
                    and attribute not in allow_values_outside_choices_attributes
                ):
                    attribute_errors[attribute].append(_("Invalid value."))

        for all_or_none in instance.get_all_or_none_attributes():
            for missing_attribute in all_or_none - instance.attributes.keys():
                if (
                    REQUIRED_ATTRIBUTE_ERROR_MESSAGE
                    not in attribute_errors[missing_attribute]
                ):
                    attribute_errors[missing_attribute].append(
                        REQUIRED_ATTRIBUTE_ERROR_MESSAGE
                    )

        if attribute_errors:
            all_errors["attributes"] = attribute_errors

        child_relation_name = instance.get_child_relation_name()
        if recursive and child_relation_name:
            # run the same validations recursively for child structural elements
            child_objects = (
                getattr(instance, child_relation_name).all().order_by("index")
            )
            child_errors = [
                self.get_attribute_validation_errors(child_obj)
                for child_obj in child_objects
            ]
            if any(errors for errors in child_errors):
                all_errors[child_relation_name] = child_errors

        return all_errors


class DetailSerializerMixin:
    def get_serializer_class(self):
        if self.action in ("retrieve", "partial_update", "update", "delete"):
            try:
                return self.serializer_class_detail
            except AttributeError:
                pass

        return super().get_serializer_class()


class HexPrimaryKeyRelatedField(serializers.PrimaryKeyRelatedField):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault("pk_field", serializers.UUIDField(format="hex"))
        super().__init__(*args, **kwargs)


class HexRelatedField(serializers.SlugRelatedField):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault("slug_field", "uuid")
        super().__init__(*args, **kwargs)

    def to_representation(self, obj):
        value = super().to_representation(obj)
        return value.hex
