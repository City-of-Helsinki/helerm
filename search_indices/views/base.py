from django_elasticsearch_dsl_drf.filter_backends import (
    CompoundSearchFilterBackend,
    FacetedSearchFilterBackend,
    FilteringFilterBackend,
    SimpleQueryStringSearchFilterBackend,
)
from django_elasticsearch_dsl_drf.viewsets import BaseDocumentViewSet

from metarecord.pagination import ESRecordPagination
from search_indices.backends.faceted_attribute_backend import FacetedAttributeBackend
from search_indices.serializers.utils import is_hidden_attribute_key
from search_indices.views.utils import (
    get_system_field_search_fields,
    populate_filter_fields_with_attributes,
)


class BaseSearchDocumentViewSet(BaseDocumentViewSet):
    pagination_class = ESRecordPagination
    lookup_field = "id"
    filter_backends = [
        CompoundSearchFilterBackend,
        FacetedAttributeBackend,
        FacetedSearchFilterBackend,
        FilteringFilterBackend,
        SimpleQueryStringSearchFilterBackend,
    ]

    faceted_search_fields = {
        "title": {
            "field": "title.keyword",
            "enabled": True,
        },
        "description": {
            "field": "description.keyword",
            "enabled": True,
        },
        "related_classification": {
            "field": "related_classification.keyword",
            "enabled": True,
        },
        "internal_description": {
            "field": "internal_description.keyword",
            "enabled": True,
        },
        "additional_information": {
            "field": "additional_information.keyword",
            "enabled": True,
        },
        "type": {
            "field": "type",
            "enabled": True,
        },
    }

    filter_fields = {}
    base_attributes = FacetedAttributeBackend.get_attributes()
    attributes = base_attributes
    populate_filter_fields_with_attributes(filter_fields, attributes)

    base_search_fields = (
        "title",
        "description",
        "related_classification",
        "internal_description",
        "additional_information",
    ) + tuple(f"attributes.{attribute}" for attribute in attributes)

    search_fields = base_search_fields

    ordering = (
        "type",
        "_score",
    )

    def _filter_search_fields_for_unauthenticated(self):
        self.search_fields = tuple(
            field for field in self.search_fields if not is_hidden_attribute_key(field)
        )

    def initial(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            self.filter_fields = self.filter_fields.copy()
            # System field contents are not public.
            self.search_fields = self.search_fields + get_system_field_search_fields(
                self.search_fields
            )
            self._filter_search_fields_for_unauthenticated()
            self.attributes = FacetedAttributeBackend.get_attributes(
                [self.document] if self.document else [],
                exclude_hidden_attributes=True,
            )
            populate_filter_fields_with_attributes(
                self.filter_fields, self.attributes, exclude_hidden_attributes=True
            )

        else:
            self.attributes = self.base_attributes
            populate_filter_fields_with_attributes(self.filter_fields, self.attributes)
            self.search_fields = (
                self.base_search_fields
                + get_system_field_search_fields(self.base_search_fields)
            )

        super().initial(request, *args, **kwargs)
