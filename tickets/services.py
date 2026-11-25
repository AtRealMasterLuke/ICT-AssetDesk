"""The ticket workflow. Views call these; nothing else changes a ticket's status.

open -> escalated -> open -> resolved, and resolved -> open when a fix did not hold.
"""

from datetime import datetime, timedelta

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from audit.models import AuditEvent
from core.models import SiteSettings
from tickets.models import (
    DIAGNOSIS_FIELDS,
    Category,
    Channel,
    Escalation,
    PasswordReset,
    Reporter,
    Status,
    Ticket,
    TicketType,
)

# Work the office starts itself has no outside reporter to name.
NEEDS_REPORTER_NAME = {TicketType.INCIDENT, TicketType.REQUEST, TicketType.EVENT}


def _lock(ticket: Ticket, *expected: Status) -> Ticket:
    """Re-read the ticket for update, refusing if its status has changed underneath us."""
    locked = Ticket.objects.select_for_update().get(pk=ticket.pk)
    if locked.status not in expected:
        raise ValidationError(f"This ticket is now {locked.get_status_display().lower()}.")
    return locked


def _check_time(value: datetime, *, not_before: datetime, label: str) -> None:
    if value > timezone.now():
        raise ValidationError(f"{label} is in the future.")
    if value < not_before:
        raise ValidationError(f"{label} is before the ticket was reported.")


def _check_links(ticket: Ticket) -> None:
    main = ticket.main_incident
    if main is not None:
        if not ticket.is_incident or not main.is_incident:
            raise ValidationError({"main_incident": "Only incidents can be linked this way."})
        if main.pk == ticket.pk:
            raise ValidationError({"main_incident": "A ticket cannot be a report of itself."})
        if main.main_incident_id or main.is_resolved:
            raise ValidationError({"main_incident": "Choose an open main incident."})
        if ticket.pk and ticket.duplicates.exists():
            raise ValidationError({"main_incident": "Other reports are linked to this ticket."})

    earlier = ticket.recurrence_of
    if earlier is not None:
        if earlier.pk == ticket.pk:
            raise ValidationError({"recurrence_of": "A ticket cannot be a repeat of itself."})
        if not earlier.is_resolved or not earlier.is_incident or not ticket.is_incident:
            raise ValidationError({"recurrence_of": "Choose a resolved incident."})


@transaction.atomic
def log_ticket(ticket: Ticket, *, reporter: dict, actor) -> Ticket:
    if ticket.category.is_reset:
        raise ValidationError({"category": "Use the password reset form."})
    ticket.type = ticket.category.ticket_type
    ticket.captured_by = actor
    ticket.captured_at = timezone.now()
    if ticket.asset_id and not ticket.room_id:
        ticket.room = ticket.asset.room
    if ticket.type in NEEDS_REPORTER_NAME and not reporter.get("name"):
        raise ValidationError({"reporter_name": "Enter who reported this."})
    _check_links(ticket)
    ticket.full_clean()
    ticket.save()
    Reporter.objects.create(ticket=ticket, **reporter)
    return ticket


@transaction.atomic
def update_ticket(ticket: Ticket, *, reporter: dict | None, actor) -> Ticket:
    current = _lock(ticket, *Status)
    if (ticket.main_incident_id, ticket.recurrence_of_id) != (
        current.main_incident_id,
        current.recurrence_of_id,
    ):
        if current.is_escalated and ticket.main_incident_id:
            raise ValidationError({"main_incident": "This ticket is with Chiromo."})
        if current.is_resolved and ticket.main_incident_id != current.main_incident_id:
            raise ValidationError({"main_incident": "Reopen the ticket first."})
        _check_links(ticket)
    # The edit form never carries these, so keep whatever the workflow last set.
    for name in ("type", "status", "resolved_at", "resolution", *DIAGNOSIS_FIELDS):
        setattr(ticket, name, getattr(current, name))
    if ticket.category.ticket_type != ticket.type:
        raise ValidationError({"category": "Choose a category of the same ticket type."})
    ticket.full_clean()
    ticket.save()

    if reporter is not None and ticket.reporter.removed_at is None:
        changed = [
            name for name, value in reporter.items() if getattr(ticket.reporter, name) != value
        ]
        if changed:
            for name in changed:
                setattr(ticket.reporter, name, reporter[name])
            ticket.reporter.save()
            AuditEvent.record(actor, "Changed reporter details", ticket.number)
    return ticket


@transaction.atomic
def save_diagnosis(ticket: Ticket, *, diagnosis: dict) -> Ticket:
    """Keep what is known so far, without resolving."""
    ticket = _lock(ticket, Status.OPEN, Status.ESCALATED)
    _require_own_diagnosis(ticket)
    _apply_diagnosis(ticket, diagnosis)
    ticket.full_clean()
    ticket.save()
    return ticket


@transaction.atomic
def resolve_incident(
    ticket: Ticket, *, diagnosis: dict, actor, resolved_at: datetime | None = None
) -> Ticket:
    ticket = _lock(ticket, Status.OPEN)
    _require_own_diagnosis(ticket)
    _apply_diagnosis(ticket, diagnosis)
    missing = {
        name: f"Fill this in before resolving: {label.lower()}."
        for name, label in DIAGNOSIS_FIELDS.items()
        if not getattr(ticket, name).strip()
    }
    if missing:
        raise ValidationError(missing)
    _finish(ticket, actor=actor, resolved_at=resolved_at)

    for report in ticket.duplicates.select_for_update().filter(status=Status.OPEN):
        report.resolution = f"Fixed with {ticket.number}"
        # A report can reach us after the fix, so never resolve it before it was made.
        _finish(report, actor=actor, resolved_at=max(ticket.resolved_at, report.reported_at))
    return ticket


@transaction.atomic
def resolve_request(
    ticket: Ticket, *, resolution: str, actor, resolved_at: datetime | None = None
) -> Ticket:
    ticket = _lock(ticket, Status.OPEN)
    if ticket.is_incident:
        raise ValidationError("Resolve an incident with its diagnosis.")
    if not resolution.strip():
        raise ValidationError({"resolution": "Say how it was resolved."})
    ticket.resolution = resolution.strip()
    return _finish(ticket, actor=actor, resolved_at=resolved_at)


@transaction.atomic
def reopen(ticket: Ticket) -> Ticket:
    ticket = _lock(ticket, Status.RESOLVED)
    if ticket.category.is_reset:
        raise ValidationError("Log another password reset instead.")
    ticket.status, ticket.resolved_at = Status.OPEN, None
    # If a report's main fix did not help it, it is a fault of its own.
    ticket.main_incident = None
    ticket.full_clean()
    ticket.save()
    return ticket


@transaction.atomic
def log_reset(*, reset: PasswordReset, reporter_type: str, reporter: dict, actor) -> Ticket:
    """Open and resolve a password reset in one step."""
    now = timezone.now()
    ticket = Ticket(
        category=Category.objects.get(is_reset=True),
        type=TicketType.REQUEST,
        summary=f"Password reset: {reset.get_account_display()}",
        reporter_type=reporter_type,
        reported_at=now,
        captured_by=actor,
        captured_at=now,
        handled_by=actor,
        status=Status.RESOLVED,
        resolved_at=now,
        resolution=f"Identity checked with {reset.get_identity_check_display()}, then reset.",
    )
    if not reporter.get("name") or not reporter.get("reference"):
        raise ValidationError("Enter the account holder's name and registration or staff number.")
    ticket.full_clean()
    ticket.save()
    Reporter.objects.create(ticket=ticket, **reporter)
    reset.ticket = ticket
    reset.full_clean()
    reset.save()
    return ticket


@transaction.atomic
def escalate(escalation: Escalation, *, ticket: Ticket, on_site, actor) -> Escalation:
    ticket = _lock(ticket, Status.OPEN)
    if ticket.main_incident_id:
        raise ValidationError(f"Escalate the main incident, {ticket.main_incident.number}.")
    _check_time(escalation.escalated_at, not_before=ticket.reported_at, label="Escalated at")
    if escalation.channel == Channel.ANYDESK and not on_site:
        raise ValidationError({"on_site": "Choose who was at the console computer."})
    escalation.ticket = ticket
    escalation.escalated_by = actor
    escalation.full_clean()
    escalation.save()
    escalation.on_site.set(on_site)
    ticket.status = Status.ESCALATED
    ticket.save()
    return escalation


@transaction.atomic
def record_return(
    ticket: Ticket, *, what_was_done: str, result: str, returned_at: datetime, on_site=None
) -> Escalation:
    ticket = _lock(ticket, Status.ESCALATED)
    escalation = ticket.escalations.get(returned_at__isnull=True)
    if returned_at > timezone.now():
        raise ValidationError({"returned_at": "This is in the future."})
    escalation.what_was_done = what_was_done.strip()
    escalation.result = result.strip()
    escalation.returned_at = returned_at
    escalation.full_clean()
    escalation.save()
    if on_site:
        escalation.on_site.set(on_site)
    ticket.status = Status.OPEN
    ticket.save()
    return escalation


def clear_old_reporters(*, actor=None) -> int:
    """Remove reporter details from tickets resolved longer ago than the officer allows."""
    settings = SiteSettings.load()
    cutoff = timezone.now() - timedelta(days=settings.reporter_retention_days)
    with transaction.atomic():
        removed = Reporter.objects.filter(
            removed_at__isnull=True, ticket__resolved_at__lt=cutoff
        ).update(name="", reference="", contact="", removed_at=timezone.now())
        settings.reporters_last_cleared_on = timezone.localdate()
        settings.save(update_fields=["reporters_last_cleared_on"])
        if removed:
            AuditEvent.record(actor, "Removed old reporter details", f"{removed} tickets")
    return removed


def _require_own_diagnosis(ticket: Ticket) -> None:
    if not ticket.is_incident:
        raise ValidationError("Only incidents have a diagnosis.")
    if ticket.main_incident_id:
        raise ValidationError(f"This is resolved with {ticket.main_incident.number}.")


def _apply_diagnosis(ticket: Ticket, diagnosis: dict) -> None:
    for name in DIAGNOSIS_FIELDS:
        if name in diagnosis:
            setattr(ticket, name, (diagnosis[name] or "").strip())


def _finish(ticket: Ticket, *, actor, resolved_at: datetime | None) -> Ticket:
    resolved_at = resolved_at or timezone.now()
    _check_time(resolved_at, not_before=ticket.reported_at, label="Resolved at")
    ticket.status, ticket.resolved_at = Status.RESOLVED, resolved_at
    ticket.handled_by = ticket.handled_by or actor
    ticket.full_clean()
    ticket.save()
    return ticket
