from search_indices.serializers.utils import is_hidden_attribute_key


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
        for attribute in attributes:
            attribute_replaced = attribute.replace(".", "+")
            # Example {"Subject.Scheme": "attributes.Subject+Scheme"}
            filter_fields[attribute] = f"attributes.{attribute_replaced}"
