from django.db import models
from django.utils.translation import gettext_lazy as _

from .base import TimeStampedModel, UUIDPrimaryKeyModel


class SystemCatalogEntryQuerySet(models.QuerySet):
    def delete(self):
        raise ValueError("System catalog entries cannot be deleted.")


class SystemCatalogEntry(TimeStampedModel, UUIDPrimaryKeyModel):
    class Source(models.TextChoices):
        SERVICENOW = "servicenow", _("ServiceNow")
        MANUAL = "manual", _("Manual")

    class State(models.TextChoices):
        IN_USE = "in_use", _("In use")
        PASSIVATED = "passivated", _("Passivated")
        REMOVED = "removed", _("Removed")
        RETIRED = "retired", _("Retired")

    source = models.CharField(
        verbose_name=_("source"), max_length=10, choices=Source.choices
    )
    key = models.CharField(
        verbose_name=_("key"), max_length=64, unique=True, editable=False
    )
    name = models.CharField(verbose_name=_("name"), max_length=256)
    logical_name = models.CharField(
        verbose_name=_("logical name"), max_length=256, blank=True, default=""
    )
    keywords = models.JSONField(verbose_name=_("keywords"), blank=True, default=list)
    state = models.CharField(
        verbose_name=_("state"),
        max_length=10,
        choices=State.choices,
        default=State.IN_USE,
    )

    objects = SystemCatalogEntryQuerySet.as_manager()

    class Meta:
        verbose_name = _("system catalog entry")
        verbose_name_plural = _("system catalog entries")

    def delete(self, using=None, keep_parents=False):
        raise ValueError("System catalog entries cannot be deleted.")
