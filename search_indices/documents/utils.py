from metarecord.models.predefined_attributes import (
    KEYWORD_MAX_LENGTH,
    SYSTEM_FIELD_IDENTIFIERS,
)
from metarecord.models.structural_element import StructuralElement


def prepare_attributes(obj: StructuralElement, prefix: str = "") -> dict:
    """
    ElasticSearch cannot handle attribute names with dots, for example "Subject.Scheme".
    This is because it tries to interpret Scheme as an attribute for Subject.
    Fix this by replacing "." with "+" when indexing the Documents.
    """
    attributes = {}
    if obj:
        attrs = obj.attributes
        for key, value in attrs.items():
            key = key.replace(".", "+")
            if key in SYSTEM_FIELD_IDENTIFIERS:
                if not isinstance(value, list):
                    continue
                systems = [
                    system
                    for system in value
                    if isinstance(system, dict)
                    and set(system) == {"key", "name", "logical_name"}
                    and isinstance(system["key"], str)
                    and system["key"]
                    and isinstance(system["name"], str)
                    and system["name"]
                    and len(system["name"]) <= KEYWORD_MAX_LENGTH
                    and isinstance(system["logical_name"], str)
                ]
                if not systems:
                    continue
                value = [system["name"] for system in systems]
                attributes[prefix + key + "+key"] = [
                    system["key"] for system in systems
                ]
                logical_names = [
                    system["logical_name"]
                    for system in systems
                    if system["logical_name"]
                ]
                if logical_names:
                    attributes[prefix + key + "+logical_name"] = logical_names
            else:
                value = str(value)
            attributes[prefix + key] = value
    return attributes
