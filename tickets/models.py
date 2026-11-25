from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q
from django.urls import reverse
from django.utils import timezone
from simple_history.models import HistoricalRecords

from assets.models import Asset, Room
from core.models import KeptModel
from core.sensitive import refuse_sensitive_text


class TicketType(models.TextChoices):
    INCIDENT = "incident", "Incident"
    REQUEST = "request", "Service request"
    CHANGE = "change", "Change"
    MAINTENANCE = "maintenance", "Preventive maintenance"
    EVENT = "event", "Event support"


class Status(models.TextChoices):
    OPEN = "open", "Open"
    ESCALATED = "escalated", "With Chiromo"
    RESOLVED = "resolved", "Resolved"


class ReporterType(models.TextChoices):
    STUDENT = "student", "Student"
    TEACHING = "teaching", "Teaching staff"
    NON_TEACHING = "non_teaching", "Non-teaching staff"


class Scope(models.TextChoices):
    DEVICE = "device", "One device"
    ACCESS_POINT = "ap", "One access point or switch"
    FLOOR = "floor", "A whole floor"
    CAMPUS = "campus", "The whole campus"


class FixKind(models.TextChoices):
    PERMANENT = "permanent", "Permanent fix"
    WORKAROUND = "workaround", "Workaround"


class NoteField(models.TextField):
    """Free text that refuses passwords, router configuration and AnyDesk IDs."""

    default_validators = [refuse_sensitive_text]


class Category(KeptModel):
    name = models.CharField(max_length=60, unique=True)
    ticket_type = models.CharField("Ticket type", max_length=12, choices=TicketType)
    is_active = models.BooleanField("Available for new tickets", default=True)
    # Marks the one category used by the password reset form.
    is_reset = models.BooleanField(default=False, editable=False)

    history = HistoricalRecords()

    class Meta:
        ordering = ["ticket_type", "name"]
        verbose_name_plural = "categories"

    def __str__(self):
        return self.name


# What must be known before an incident can be resolved, with the words used on screen.
DIAGNOSIS_FIELDS = {
    "scope": "How far it spread",
    "evidence": "Evidence",
    "cause": "Cause",
    "fix": "Fix",
    "tested_how": "How the fix was tested",
    "fix_kind": "Permanent or workaround",
}


def _diagnosis_is_complete() -> Q:
    return (
        ~Q(scope="")
        & ~Q(evidence="")
        & ~Q(cause="")
        & ~Q(fix="")
        & ~Q(tested_how="")
        & ~Q(fix_kind="")
    )


class Ticket(KeptModel):
    type = models.CharField(max_length=12, choices=TicketType, editable=False)
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="tickets")
    status = models.CharField(
        max_length=10, choices=Status, default=Status.OPEN, editable=False, db_index=True
    )
    summary = models.CharField(
        "Symptom or request",
        max_length=200,
        validators=[refuse_sensitive_text],
        help_text="What they see, in plain words. No names or passwords.",
    )
    details = NoteField("More detail", blank=True)

    reporter_type = models.CharField("Reported by", max_length=12, choices=ReporterType)
    reported_at = models.DateTimeField("Reported at", default=timezone.now)
    captured_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+", editable=False
    )
    captured_at = models.DateTimeField(default=timezone.now, editable=False)
    handled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="handled_tickets",
        null=True,
        blank=True,
    )

    asset = models.ForeignKey(
        Asset, on_delete=models.PROTECT, related_name="tickets", null=True, blank=True
    )
    room = models.ForeignKey(
        Room, on_delete=models.PROTECT, related_name="tickets", null=True, blank=True
    )
    personal_device = models.CharField(
        max_length=80,
        blank=True,
        validators=[refuse_sensitive_text],
        help_text="For someone's own laptop or phone, e.g. Android phone.",
    )

    scope = models.CharField("How far it spread", max_length=10, choices=Scope, blank=True)
    evidence = NoteField(blank=True, help_text="What you saw that pointed to the cause.")
    cause = NoteField(blank=True)
    fix = NoteField(blank=True)
    tested_how = NoteField("How the fix was tested", blank=True)
    fix_kind = models.CharField(
        "Permanent or workaround", max_length=12, choices=FixKind, blank=True
    )
    resolution = NoteField("How it was resolved", blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True, editable=False)

    main_incident = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        related_name="duplicates",
        null=True,
        blank=True,
        help_text="The open incident this is another report of.",
    )
    recurrence_of = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        related_name="recurrences",
        null=True,
        blank=True,
        help_text="The resolved fault that has come back.",
    )

    history = HistoricalRecords()

    class Meta:
        ordering = ["-reported_at", "-pk"]
        constraints = [
            models.CheckConstraint(
                condition=Q(status=Status.RESOLVED, resolved_at__isnull=False)
                | (~Q(status=Status.RESOLVED) & Q(resolved_at__isnull=True)),
                name="ticket_resolved_has_time",
            ),
            models.CheckConstraint(
                condition=~Q(status=Status.RESOLVED)
                | ~Q(type=TicketType.INCIDENT)
                | Q(main_incident__isnull=False)
                | _diagnosis_is_complete(),
                name="ticket_resolved_fault_is_explained",
            ),
            models.CheckConstraint(
                condition=~Q(status=Status.RESOLVED)
                | Q(type=TicketType.INCIDENT)
                | ~Q(resolution=""),
                name="ticket_resolved_request_is_explained",
            ),
            models.CheckConstraint(
                condition=Q(resolved_at__isnull=True) | Q(resolved_at__gte=F("reported_at")),
                name="ticket_resolved_after_reported",
            ),
            models.CheckConstraint(
                condition=Q(reported_at__lte=F("captured_at")),
                name="ticket_reported_before_captured",
            ),
        ]

    def __str__(self):
        return f"{self.number} {self.summary}"

    @classmethod
    def from_db(cls, db, field_names, values):
        ticket = super().from_db(db, field_names, values)
        ticket._captured = (
            ticket.__dict__.get("captured_at"),
            ticket.__dict__.get("captured_by_id"),
        )
        return ticket

    def save(self, *args, **kwargs):
        captured = getattr(self, "_captured", None)
        if captured is not None and captured != (self.captured_at, self.captured_by_id):
            raise ValueError("Who captured a ticket, and when, cannot be changed.")
        super().save(*args, **kwargs)
        self._captured = (self.captured_at, self.captured_by_id)

    def get_absolute_url(self):
        return reverse("ticket_detail", args=[self.pk])

    def clean(self):
        if self.reported_at and self.reported_at > timezone.now():
            raise ValidationError({"reported_at": "This is in the future."})

    @property
    def number(self) -> str:
        return f"T-{self.pk:04d}" if self.pk else "New ticket"

    @property
    def is_incident(self) -> bool:
        return self.type == TicketType.INCIDENT

    @property
    def is_resolved(self) -> bool:
        return self.status == Status.RESOLVED

    @property
    def is_escalated(self) -> bool:
        return self.status == Status.ESCALATED

    @property
    def place(self):
        return self.room or (self.asset.room if self.asset_id else None)

    @property
    def time_total(self) -> timedelta:
        return (self.resolved_at or timezone.now()) - self.reported_at

    @property
    def time_with_chiromo(self) -> timedelta:
        return sum((visit.duration for visit in self.escalations.all()), timedelta())

    @property
    def time_on_campus(self) -> timedelta:
        return max(self.time_total - self.time_with_chiromo, timedelta())


class Reporter(KeptModel):
    """Who reported a ticket. Kept apart, without history, so it can be truly removed."""

    ticket = models.OneToOneField(Ticket, on_delete=models.PROTECT, related_name="reporter")
    name = models.CharField("Name", max_length=100, blank=True)
    reference = models.CharField("Registration or staff number", max_length=40, blank=True)
    contact = models.CharField("Phone or email", max_length=100, blank=True)
    removed_at = models.DateTimeField(null=True, editable=False)

    def __str__(self):
        return self.name or "Reporter details removed"


class AccountKind(models.TextChoices):
    AD = "ad", "AD account (Wi-Fi, portals, Mtihani)"
    EMAIL = "email", "School email (Google Admin)"


class IdentityCheck(models.TextChoices):
    SCHOOL_ID = "school_id", "School ID"
    EXAM_CARD = "exam_card", "Exam card"
    STAFF_ID = "staff_id", "Staff ID"
    REG_NUMBER = "reg_number", "Registration number only"


class PasswordReset(KeptModel):
    ticket = models.OneToOneField(Ticket, on_delete=models.PROTECT, related_name="reset")
    account = models.CharField(max_length=5, choices=AccountKind)
    identity_check = models.CharField("Identity checked with", max_length=12, choices=IdentityCheck)
    fallback_note = NoteField(
        "Why no card was shown",
        blank=True,
        help_text="Needed for a registration number: say how you confirmed who they are.",
    )

    history = HistoricalRecords()

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=~Q(identity_check=IdentityCheck.REG_NUMBER) | ~Q(fallback_note=""),
                name="reset_reg_number_needs_note",
                violation_error_message="Say why no card was shown and how you confirmed them.",
            ),
            models.CheckConstraint(
                condition=~Q(identity_check=""), name="reset_needs_identity_check"
            ),
        ]

    def __str__(self):
        return f"{self.get_account_display()} reset"


class Channel(models.TextChoices):
    ANYDESK = "anydesk", "AnyDesk through the console port"
    PHONE = "phone", "Phone"
    EMAIL = "email", "Email"


class Escalation(KeptModel):
    """One spell of waiting on main ICT at Chiromo."""

    ticket = models.ForeignKey(Ticket, on_delete=models.PROTECT, related_name="escalations")
    escalated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+", editable=False
    )
    escalated_at = models.DateTimeField("Escalated at", default=timezone.now)
    contact = models.CharField("Who at Chiromo", max_length=100)
    channel = models.CharField("How", max_length=8, choices=Channel)
    on_site = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        blank=True,
        related_name="+",
        verbose_name="On site here",
        help_text="Needed for AnyDesk: everyone who was at the console computer.",
    )
    what_was_done = NoteField("What Chiromo did", blank=True)
    result = NoteField(blank=True)
    returned_at = models.DateTimeField("Came back at", null=True, blank=True)

    history = HistoricalRecords(m2m_fields=[on_site])

    class Meta:
        ordering = ["-escalated_at", "-pk"]
        constraints = [
            models.CheckConstraint(
                condition=Q(returned_at__isnull=True) | Q(returned_at__gte=F("escalated_at")),
                name="escalation_returned_after_sent",
                violation_error_message="It cannot come back before it was sent.",
            ),
            models.CheckConstraint(
                condition=Q(returned_at__isnull=True) | (~Q(what_was_done="") & ~Q(result="")),
                name="escalation_return_is_explained",
                violation_error_message="Say what Chiromo did and the result.",
            ),
        ]

    def __str__(self):
        return f"{self.ticket.number} to Chiromo"

    @property
    def duration(self) -> timedelta:
        return (self.returned_at or timezone.now()) - self.escalated_at
