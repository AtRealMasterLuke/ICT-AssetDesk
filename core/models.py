from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class DeletionNotAllowed(Exception):
    """Raised when code tries to delete a record that must be kept."""


class KeptQuerySet(models.QuerySet):
    def delete(self):
        raise DeletionNotAllowed(f"{self.model.__name__} records are kept, not deleted.")


class KeptModel(models.Model):
    """A record that is never deleted. The database user is refused DELETE as well."""

    objects = KeptQuerySet.as_manager()

    class Meta:
        abstract = True

    def delete(self, *args, **kwargs):
        raise DeletionNotAllowed(f"{type(self).__name__} records are kept, not deleted.")


class SiteSettings(models.Model):
    """The single row of settings the ICT officer controls."""

    reporter_retention_days = models.PositiveSmallIntegerField(
        "Remove reporter details after (days)",
        default=365,
        validators=[MinValueValidator(30), MaxValueValidator(1825)],
        help_text="Counted from when the ticket is resolved. Between 30 and 1825 days.",
    )
    reporters_last_cleared_on = models.DateField(null=True, editable=False)

    class Meta:
        verbose_name_plural = "site settings"

    def __str__(self):
        return "Site settings"

    def clean(self):
        if SiteSettings.objects.exclude(pk=self.pk).exists():
            raise ValidationError("There is only one settings row.")

    @classmethod
    def load(cls) -> "SiteSettings":
        return cls.objects.get_or_create(pk=1)[0]
