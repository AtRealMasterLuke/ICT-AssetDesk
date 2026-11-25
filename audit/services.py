"""Read the history tables. Nothing here, or anywhere in the app, writes to the past."""

from dataclasses import dataclass, field
from datetime import datetime

from django.apps import apps
from django.db import models
from django.utils import timezone

from accounts.models import User
from assets.models import Asset, AssetMove, Room
from audit.models import AuditEvent
from tickets.models import Category, Escalation, PasswordReset, Ticket

# Reporter is deliberately absent: those details must be removable.
AUDITED = {
    "Asset": Asset,
    "Ticket": Ticket,
    "Escalation": Escalation,
    "Password reset": PasswordReset,
    "Room": Room,
    "Category": Category,
    "Account": User,
}
_KINDS = {"+": "Added", "~": "Changed", "-": "Deleted"}
PAGE_SIZE = 60
EMPTY = "empty"


@dataclass(frozen=True)
class Entry:
    at: datetime
    person: object
    what: str
    target: str
    changes: list = field(default_factory=list)


def append_only_models() -> list[type[models.Model]]:
    """Models whose rows are written once: every history table, moves and audit events."""
    history = [
        model
        for model in apps.get_models(include_auto_created=True)
        if model.__name__.startswith("Historical")
    ]
    return [*history, AssetMove, AuditEvent]


def recent_entries(*, record="", number=None, person=None, limit=PAGE_SIZE) -> list[Entry]:
    chosen = {record: AUDITED[record]} if record else AUDITED
    entries = []
    for name, model in chosen.items():
        rows = model.history.select_related("history_user").order_by("-history_date")
        if number:
            rows = rows.filter(id=number)
        if person:
            rows = rows.filter(history_user=person)
        entries += [_from_history(name, row) for row in rows[:limit]]
    if not record and not number:
        events = AuditEvent.objects.select_related("actor")
        if person:
            events = events.filter(actor=person)
        entries += [
            Entry(event.at, event.actor, event.action, event.target) for event in events[:limit]
        ]
    return sorted(entries, key=lambda entry: entry.at, reverse=True)[:limit]


def _from_history(name: str, row) -> Entry:
    previous = row.prev_record if row.history_type == "~" else None
    target = getattr(row, "tag", "") or getattr(row, "username", "") or getattr(row, "name", "")
    target = target or (f"T-{row.id:04d}" if name == "Ticket" else f"number {row.id}")
    return Entry(
        row.history_date,
        row.history_user,
        f"{_KINDS[row.history_type]} {name.lower()}",
        target,
        _changes(previous, row) if previous is not None else [],
    )


def _changes(old, new) -> list[tuple[str, str, str]]:
    """Every field that differs. The library's own comparison skips fields that forms cannot
    edit, which would hide a ticket's status and the time it was resolved."""
    changes = []
    for model_field in new.tracked_fields:
        if getattr(old, model_field.attname) != getattr(new, model_field.attname):
            changes.append((model_field, _shown(old, model_field), _shown(new, model_field)))
    for model_field in new._history_m2m_fields:
        before, after = _shown_people(old, model_field), _shown_people(new, model_field)
        if before != after:
            changes.append((model_field, before, after))
    return [(_label(model_field), before, after) for model_field, before, after in changes]


def _label(model_field) -> str:
    label = str(model_field.verbose_name)
    return label[:1].upper() + label[1:]


def _shown(row, model_field) -> str:
    value = getattr(row, model_field.attname)
    if value in (None, ""):
        return EMPTY
    if isinstance(value, datetime):
        return timezone.localtime(value).strftime("%d %b %Y %H:%M")
    if isinstance(value, bool):
        return "yes" if value else "no"
    if model_field.is_relation:
        return str(getattr(row, model_field.name))
    if model_field.choices:
        return str(getattr(row, f"get_{model_field.name}_display")())
    return str(value)


def _shown_people(row, model_field) -> str:
    links = getattr(row, model_field.name).all()
    key = model_field.m2m_reverse_field_name()
    return ", ".join(sorted(str(getattr(link, key)) for link in links)) or EMPTY
