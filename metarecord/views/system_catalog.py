from rest_framework import mixins, permissions, serializers, viewsets

from metarecord.models import SystemCatalogEntry


class SystemCatalogEntrySerializer(serializers.ModelSerializer):
    selectable_for_new_description = serializers.SerializerMethodField()

    class Meta:
        model = SystemCatalogEntry
        fields = (
            "key",
            "source",
            "name",
            "logical_name",
            "alias",
            "state",
            "selectable_for_new_description",
        )

    def get_selectable_for_new_description(self, obj):
        return obj.is_selectable_for_new_description()


class SystemCatalogViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    queryset = SystemCatalogEntry.objects.order_by("name", "key")
    serializer_class = SystemCatalogEntrySerializer
    permission_classes = (permissions.IsAuthenticated,)
    pagination_class = None
