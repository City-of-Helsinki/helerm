from django.db import models
from django.utils.translation import gettext_lazy as _

from .base import TimeStampedModel, UUIDPrimaryKeyModel
from .predefined_attributes import KEYWORD_MAX_LENGTH, SYSTEM_CATALOG_KEY_MAX_LENGTH


class SystemCatalogEntryQuerySet(models.QuerySet):
    def delete(self):
        raise ValueError("System catalog entries cannot be deleted.")

    def selectable_for_new_description(self):
        return self.filter(state__in=SystemCatalogEntry.SELECTABLE_STATES)


class SystemCatalogEntry(TimeStampedModel, UUIDPrimaryKeyModel):
    class Source(models.TextChoices):
        SERVICENOW = "servicenow", _("ServiceNow")
        MANUAL = "manual", _("Manual")

    class State(models.TextChoices):
        IN_USE = "in_use", _("In use")
        WITHDRAWN = "withdrawn", _("Withdrawn")
        MISSING = "missing", _("Missing")
        RETIRED = "retired", _("Retired")

    SELECTABLE_STATES = (State.IN_USE,)

    source = models.CharField(
        verbose_name=_("source"), max_length=10, choices=Source.choices
    )
    key = models.CharField(
        verbose_name=_("key"),
        max_length=SYSTEM_CATALOG_KEY_MAX_LENGTH,
        unique=True,
        editable=False,
    )
    name = models.CharField(verbose_name=_("name"), max_length=KEYWORD_MAX_LENGTH)
    logical_name = models.CharField(
        verbose_name=_("logical name"),
        max_length=KEYWORD_MAX_LENGTH,
        blank=True,
        default="",
    )
    alias = models.CharField(
        verbose_name=_("alias"),
        max_length=KEYWORD_MAX_LENGTH,
        blank=True,
        default="",
    )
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

    def is_selectable_for_new_description(self):
        return self.state in self.SELECTABLE_STATES

    def delete(self, using=None, keep_parents=False):
        raise ValueError("System catalog entries cannot be deleted.")
