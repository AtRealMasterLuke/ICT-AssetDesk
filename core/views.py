from dataclasses import dataclass

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import models
from django.forms import ModelForm
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_POST

from accounts.policy import Action, can, requires
from assets.forms import AssetTypeForm, RoomForm
from assets.models import AssetType, Room
from core.forms import RetentionForm
from core.models import SiteSettings
from tickets.forms import CategoryForm
from tickets.models import Category, Status, Ticket
from tickets.services import clear_old_reporters


@require_GET
@requires(Action.VIEW_TICKETS)
def home(request):
    """Search past fixes, and see what is waiting."""
    waiting = Ticket.objects.exclude(status=Status.RESOLVED).select_related(
        "category", "room", "asset", "handled_by"
    )
    context = {
        "with_chiromo": waiting.filter(status=Status.ESCALATED),
        "open_tickets": waiting.filter(status=Status.OPEN).order_by("reported_at")[:20],
        "open_count": waiting.filter(status=Status.OPEN).count(),
    }
    return render(request, "home.html", context)


@dataclass(frozen=True)
class Reference:
    """A list the ICT officer edits: rooms, asset types or ticket categories."""

    title: str
    singular: str
    model: type[models.Model]
    form: type[ModelForm]
    action: Action

    @property
    def items(self):
        items = self.model.objects.all()
        # The password reset category drives its own form, so it is not editable.
        return items.filter(is_reset=False) if self.model is Category else items


REFERENCES = {
    "categories": Reference(
        "Ticket categories", "a category", Category, CategoryForm, Action.MANAGE_CATEGORIES
    ),
    "rooms": Reference("Rooms", "a room", Room, RoomForm, Action.MANAGE_PLACES),
    "asset-types": Reference(
        "Asset types", "an asset type", AssetType, AssetTypeForm, Action.MANAGE_PLACES
    ),
}


def _reference(request, kind: str) -> Reference:
    reference = REFERENCES.get(kind)
    if reference is None:
        raise Http404
    if not can(request.user, reference.action):
        raise PermissionDenied
    return reference


@require_GET
@requires(Action.MANAGE_CATEGORIES)
def settings_home(request):
    return render(request, "settings/home.html", {"references": REFERENCES})


@require_GET
def reference_list(request, kind):
    context = {"kind": kind, "reference": _reference(request, kind)}
    return render(request, "settings/reference_list.html", context)


def reference_edit(request, kind, pk=None):
    reference = _reference(request, kind)
    item = get_object_or_404(reference.items, pk=pk) if pk else None
    form = reference.form(request.POST or None, instance=item)
    if request.method == "POST" and form.is_valid():
        saved = form.save()
        messages.success(request, f"Saved {saved}.")
        return redirect("reference_list", kind=kind)
    title = f"Edit {item}" if item else f"Add {reference.singular}"
    return render(request, "form_page.html", {"form": form, "title": title})


@requires(Action.MANAGE_RETENTION)
def retention(request):
    settings = SiteSettings.load()
    form = RetentionForm(request.POST or None, instance=settings)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Saved.")
        return redirect("retention")
    return render(request, "settings/retention.html", {"form": form, "settings": settings})


@require_POST
@requires(Action.MANAGE_RETENTION)
def clear_reporters(request):
    removed = clear_old_reporters(actor=request.user)
    messages.success(request, f"Removed reporter details from {removed} tickets.")
    return redirect("retention")
