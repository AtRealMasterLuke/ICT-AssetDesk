from django.conf import settings
from django.db import models

from core.models import KeptModel


class AuditEvent(KeptModel):
    """Something worth recording that has no version history, such as an export.

    Reporter details are personal data that must be removable, so changes to them are
    recorded here without the values.
    """

    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT)
    at = models.DateTimeField(auto_now_add=True, db_index=True)
    action = models.CharField(max_length=100)
    target = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["-at", "-pk"]

    def __str__(self):
        return f"{self.action} {self.target}".strip()

    @classmethod
    def record(cls, actor, action: str, target="") -> "AuditEvent":
        return cls.objects.create(actor=actor, action=action, target=str(target)[:200])
