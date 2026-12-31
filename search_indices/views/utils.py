from metarecord.models.predefined_attributes import SYSTEM_FIELD_IDENTIFIERS
from search_indices.serializers.utils import is_hidden_attribute_key


def is_system_field_attribute(attribute: str) -> bool:
    base_attribute = attribute.split(".", 1)[0].split("+", 1)[0]
    return base_attribute.rsplit("_", 1)[-1] in SYSTEM_FIELD_IDENTIFIERS


def get_system_field_search_fields(search_fields: tuple) -> tuple:
    return tuple(
        f"{field}+{detail}"
        for field in search_fields
        if field.startswith("attributes.")
        and is_system_field_attribute(field.removeprefix("attributes."))
        for detail in ("logical_name", "key")
    )


def _filter_attributes(filter_fields: dict, attributes: list) -> None:
    attributes_to_filter = list(attributes)
    for attribute in attributes:
        if is_system_field_attribute(attribute):
            attributes_to_filter.extend(
                (f"{attribute}.logical_name", f"{attribute}.key")
            )

    for attribute in attributes_to_filter:
        attribute_replaced = attribute.replace(".", "+")
        # Example {"Subject.Scheme": "attributes.Subject+Scheme"}
        filter_field = f"attributes.{attribute_replaced}"
        if is_system_field_attribute(attribute):
            filter_field += ".keyword"
        filter_fields[attribute] = filter_field


def populate_filter_fields_with_attributes(
    filter_fields: dict, attributes: list, exclude_hidden_attributes: bool = False
) -> None:
    """
    Fetch the filter fields from the indexed attributes.
    """
    if exclude_hidden_attributes:
        for attribute in tuple(filter_fields):
            if is_hidden_attribute_key(attribute):
                filter_fields.pop(attribute, None)

    if attributes:
        _filter_attributes(filter_fields, attributes)
