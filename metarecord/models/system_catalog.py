from django.core.exceptions import ValidationError
from django.db import IntegrityError, models, router, transaction
from django.utils.translation import gettext_lazy as _

from .base import TimeStampedModel, UUIDPrimaryKeyModel


class SystemCatalogEntry(TimeStampedModel, UUIDPrimaryKeyModel):
    MANUAL_KEY_PREFIX = "TOJ-"

    class Source(models.TextChoices):
        SERVICENOW = "servicenow", _("ServiceNow")
        MANUAL = "manual", _("Manual")

    class State(models.TextChoices):
        ACTIVE = "active", _("Active")
        PASSIVATED = "passivated", _("Passivated")
        DEPARTED = "departed", _("Departed")
        DEACTIVATED = "deactivated", _("Deactivated")

    key = models.CharField(
        verbose_name=_("key"), max_length=255, unique=True, editable=False
    )
    source = models.CharField(
        verbose_name=_("source"), max_length=16, choices=Source.choices
    )
    name = models.CharField(verbose_name=_("name"), max_length=256)
    logical_name = models.CharField(verbose_name=_("logical name"), max_length=256)
    keywords = models.JSONField(verbose_name=_("keywords"), default=list, blank=True)
    state = models.CharField(
        verbose_name=_("state"),
        max_length=16,
        choices=State.choices,
        default=State.ACTIVE,
    )

    class Meta:
        verbose_name = _("system catalog entry")
        verbose_name_plural = _("system catalog entries")
        ordering = ("key",)

    @classmethod
    def _next_manual_key(cls, using):
        used_numbers = []
        keys = (
            cls.objects.using(using)
            .filter(key__startswith=cls.MANUAL_KEY_PREFIX)
            .values_list("key", flat=True)
        )
        for key in keys:
            suffix = key[len(cls.MANUAL_KEY_PREFIX) :]
            if suffix.isascii() and suffix.isdecimal():
                used_numbers.append(int(suffix))

        return f"{cls.MANUAL_KEY_PREFIX}{max(used_numbers, default=0) + 1:04d}"

    def save(self, *args, **kwargs):
        using = kwargs.get("using") or router.db_for_write(type(self), instance=self)

        if not self._state.adding:
            persisted_key = (
                type(self)
                .objects.using(using)
                .filter(pk=self.pk)
                .values_list("key", flat=True)
                .first()
            )
            if persisted_key is not None and persisted_key != self.key:
                raise ValidationError({"key": _("Catalog keys cannot be changed.")})
            return super().save(*args, **kwargs)

        if self.source == self.Source.MANUAL:
            if self.key:
                raise ValidationError(
                    {"key": _("Manual catalog keys are generated automatically.")}
                )

            while True:
                self.key = type(self)._next_manual_key(using)
                try:
                    with transaction.atomic(using=using):
                        return super().save(*args, **kwargs)
                except IntegrityError:
                    key = self.key
                    self.key = ""
                    if not type(self).objects.using(using).filter(key=key).exists():
                        raise

        if not self.key:
            raise ValidationError({"key": _("A key is required for this source.")})

        return super().save(*args, **kwargs)

    def __str__(self):
        return self.name

    @property
    def selectable(self):
        return self.state == self.State.ACTIVE or (
            self.source == self.Source.SERVICENOW
            and self.state == self.State.PASSIVATED
        )
