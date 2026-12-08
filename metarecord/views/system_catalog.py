from rest_framework import mixins, serializers, viewsets
from rest_framework.permissions import IsAuthenticated

from metarecord.models import SystemCatalogEntry
from metarecord.pagination import MetaRecordPagination


class SystemCatalogEntrySerializer(serializers.ModelSerializer):
    selectable = serializers.BooleanField(read_only=True)

    class Meta:
        model = SystemCatalogEntry
        fields = (
            "key",
            "source",
            "name",
            "logical_name",
            "keywords",
            "state",
            "selectable",
        )
        read_only_fields = fields


class SystemCatalogViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    queryset = SystemCatalogEntry.objects.all()
    serializer_class = SystemCatalogEntrySerializer
    permission_classes = (IsAuthenticated,)
    pagination_class = MetaRecordPagination
