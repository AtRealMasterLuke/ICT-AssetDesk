from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.urls import reverse
from simple_history.models import HistoricalRecords

from core.models import KeptModel
from core.sensitive import refuse_sensitive_text


class Faculty(models.TextChoices):
    LAW = "law", "Law"
    ARTS = "arts", "Arts"
    BUSINESS = "business", "Business Management"
    SHARED = "shared", "Shared"


class Floor(models.IntegerChoices):
    ONE = 1, "Floor 1"
    TWO = 2, "Floor 2"
    THREE = 3, "Floor 3"
    FOUR = 4, "Floor 4"
    FIVE = 5, "Floor 5"
    SIX = 6, "Floor 6"


class Room(KeptModel):
    name = models.CharField(max_length=60)
    floor = models.PositiveSmallIntegerField(choices=Floor)
    faculty = models.CharField(
        max_length=10,
        choices=Faculty,
        help_text="Use Shared for places such as the server room or library.",
    )

    history = HistoricalRecords()

    class Meta:
        ordering = ["floor", "name"]
        constraints = [
            models.UniqueConstraint(fields=["floor", "name"], name="room_unique_on_floor"),
            models.CheckConstraint(
                condition=Q(floor__gte=1, floor__lte=6), name="room_floor_1_to_6"
            ),
        ]

    def __str__(self):
        return f"{self.name}, floor {self.floor}"


class AssetType(KeptModel):
    name = models.CharField(max_length=60, unique=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class AssetStatus(models.TextChoices):
    IN_USE = "in_use", "In use"
    IN_STORE = "in_store", "In store"
    UNDER_REPAIR = "under_repair", "Under repair"
    RETIRED = "retired", "Retired"


class Asset(KeptModel):
    tag = models.CharField("Asset tag", max_length=40, unique=True)
    serial = models.CharField("Serial number", max_length=80, unique=True)
    asset_type = models.ForeignKey(AssetType, on_delete=models.PROTECT, verbose_name="Type")
    make = models.CharField(max_length=60)
    model = models.CharField(max_length=80)
    room = models.ForeignKey(Room, on_delete=models.PROTECT, related_name="assets")
    status = models.CharField(max_length=15, choices=AssetStatus, default=AssetStatus.IN_USE)
    retired_reason = models.CharField(
        "Reason for retiring", max_length=200, blank=True, validators=[refuse_sensitive_text]
    )
    entered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+", editable=False
    )
    entered_at = models.DateTimeField(auto_now_add=True)

    history = HistoricalRecords()

    class Meta:
        ordering = ["tag"]
        constraints = [
            models.CheckConstraint(
                condition=~Q(status=AssetStatus.RETIRED) | ~Q(retired_reason=""),
                name="asset_retired_needs_reason",
                violation_error_message="Say why the asset is being retired.",
            ),
        ]

    def __str__(self):
        return f"{self.tag} ({self.make} {self.model})"

    def get_absolute_url(self):
        return reverse("asset_detail", args=[self.pk])

    def clean(self):
        # Serials are compared as printed on labels: no stray spaces, one letter case.
        self.serial = (self.serial or "").strip().upper()
        self.tag = (self.tag or "").strip().upper()
        if not self.serial:
            raise ValidationError({"serial": "Enter the serial number."})

    @property
    def is_retired(self) -> bool:
        return self.status == AssetStatus.RETIRED


class AssetMove(KeptModel):
    """One move between rooms. Written once, never changed."""

    asset = models.ForeignKey(Asset, on_delete=models.PROTECT, related_name="moves")
    from_room = models.ForeignKey(Room, on_delete=models.PROTECT, related_name="+")
    to_room = models.ForeignKey(Room, on_delete=models.PROTECT, related_name="+")
    reason = models.CharField(max_length=200, blank=True, validators=[refuse_sensitive_text])
    moved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    moved_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-moved_at", "-pk"]

    def __str__(self):
        return f"{self.asset.tag}: {self.from_room} to {self.to_room}"
