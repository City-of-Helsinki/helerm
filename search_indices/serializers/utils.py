from typing import Optional

from elasticsearch_dsl.response.hit import Hit

from metarecord.models.predefined_attributes import (
    HIDDEN_ATTRIBUTE_IDENTIFIERS,
    SYSTEM_FIELD_IDENTIFIERS,
)


def is_hidden_attribute_key(key: str) -> bool:
    attribute = key.removeprefix("attributes.")
    attribute_identifier = (
        attribute.partition("+")[0].partition(".")[0].rsplit("_", 1)[-1]
    )
    return attribute_identifier in HIDDEN_ATTRIBUTE_IDENTIFIERS


def is_system_attribute_detail_key(key: str) -> bool:
    attribute, separator, detail = key.partition("+")
    return (
        bool(separator)
        and detail in {"logical_name", "key"}
        and attribute.rsplit("_", 1)[-1] in SYSTEM_FIELD_IDENTIFIERS
    )


def get_attributes(
    obj: Hit, attribute_field_name: str, authenticated: bool
) -> Optional[dict]:
    """
    Fetch attributes from index and revert the attribute names that
    have "." replaced with "+".
    """
    attrs = getattr(obj, attribute_field_name)
    if attrs:
        attributes = {}
        attrs = attrs.to_dict()
        for key, value in attrs.items():
            if is_system_attribute_detail_key(key):
                continue

            key = key.replace("+", ".")

            if not authenticated and is_hidden_attribute_key(key):
                continue

            attributes[key] = value

        return attributes
    return None
