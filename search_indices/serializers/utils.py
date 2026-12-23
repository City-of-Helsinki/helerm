from typing import Optional

from elasticsearch_dsl.response.hit import Hit

from metarecord.models.predefined_attributes import HIDDEN_ATTRIBUTE_IDENTIFIERS


def is_hidden_attribute_key(key: str) -> bool:
    return key.rsplit("_", 1)[-1] in HIDDEN_ATTRIBUTE_IDENTIFIERS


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
            key = key.replace("+", ".")

            if not authenticated and is_hidden_attribute_key(key):
                continue

            attributes[key] = value

        return attributes
    return None
