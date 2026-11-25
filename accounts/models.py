from django.contrib.auth.models import AbstractUser, UserManager
from django.db import models
from django.db.models import Q
from django.utils import timezone
from simple_history.models import HistoricalRecords

from core.models import DeletionNotAllowed, KeptQuerySet


class Role(models.TextChoices):
    OFFICER = "officer", "ICT Officer"
    INTERN = "intern", "ICT Intern"
    VIEWER = "viewer", "Viewer"


class AccountManager(UserManager.from_queryset(KeptQuerySet)):
    def create_superuser(self, username, email=None, password=None, **extra):
        extra.setdefault("role", Role.OFFICER)
        return super().create_superuser(username, email, password, **extra)

    def support_staff(self):
        """People who can handle tickets today: officers and interns with current access."""
        return self.filter(
            Q(access_ends_on__isnull=True) | Q(access_ends_on__gte=timezone.localdate()),
            is_active=True,
            role__in=[Role.OFFICER, Role.INTERN],
        ).order_by("first_name", "username")


class User(AbstractUser):
    role = models.CharField(max_length=10, choices=Role, default=Role.VIEWER)
    access_ends_on = models.DateField(
        "Access ends on",
        null=True,
        blank=True,
        help_text="Last day this person can sign in. Required for interns.",
    )

    objects = AccountManager()
    history = HistoricalRecords(excluded_fields=["password", "last_login"])

    class Meta(AbstractUser.Meta):
        constraints = [
            models.CheckConstraint(
                condition=~Q(role=Role.INTERN) | Q(access_ends_on__isnull=False),
                name="user_intern_has_end_date",
                violation_error_message="Give every intern the date their access ends.",
            ),
        ]

    def __str__(self):
        return self.get_full_name() or self.username

    def save(self, *args, **kwargs):
        # Signing in only touches last_login, which is not worth an audit entry.
        if set(kwargs.get("update_fields") or ()) == {"last_login"}:
            self.skip_history_when_saving = True
            try:
                return super().save(*args, **kwargs)
            finally:
                del self.skip_history_when_saving
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise DeletionNotAllowed("Accounts are switched off, not deleted.")

    @property
    def has_current_access(self) -> bool:
        return self.access_ends_on is None or self.access_ends_on >= timezone.localdate()
