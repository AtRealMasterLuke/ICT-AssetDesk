import csv

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from accounts.policy import Action, requires
from assets.models import Asset
from audit.models import AuditEvent
from core.forms import add_service_errors
from tickets import services
from tickets.forms import (
    DiagnosisForm,
    EscalationForm,
    ResetForm,
    ResolveRequestForm,
    ReturnForm,
    TicketEditForm,
    TicketFilterForm,
    TicketForm,
)
from tickets.models import Ticket
from tickets.similar import find_similar

LIST_RELATIONS = ("category", "room", "asset", "handled_by")


@require_GET
@requires(Action.VIEW_TICKETS)
def ticket_list(request):
    filters = TicketFilterForm(request.GET)
    tickets = filters.apply(Ticket.objects.select_related(*LIST_RELATIONS))
    page = Paginator(tickets, 25).get_page(request.GET.get("page"))
    return render(request, "tickets/ticket_list.html", {"filters": filters, "page": page})


@require_GET
@requires(Action.VIEW_TICKETS)
def ticket_detail(request, pk):
    return _render_detail(request, _get_ticket(pk))


@requires(Action.LOG_TICKET)
def ticket_create(request):
    initial = {name: request.GET[name] for name in ("summary", "asset") if name in request.GET}
    earlier = None
    if request.GET.get("recurrence_of", "").isdigit():
        earlier = Ticket.objects.filter(pk=request.GET["recurrence_of"]).first()
    if earlier is not None:
        initial |= {"recurrence_of": earlier.pk, "category": earlier.category_id}
        initial |= {"room": earlier.room_id}
        initial.setdefault("summary", earlier.summary)
        if earlier.asset_id:
            initial.setdefault("asset", earlier.asset.tag)

    form = TicketForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        try:
            ticket = services.log_ticket(
                form.save(commit=False), reporter=form.reporter_data, actor=request.user
            )
        except ValidationError as error:
            add_service_errors(form, error)
        else:
            messages.success(request, f"Logged {ticket.number}.")
            return redirect(ticket)
    context = {"form": form, "earlier": earlier, "asset_tags": _asset_tags()}
    return render(request, "tickets/ticket_form.html", context)


@requires(Action.EDIT_TICKET)
def ticket_edit(request, pk):
    ticket = _get_ticket(pk)
    form = TicketEditForm(request.POST or None, instance=ticket)
    if request.method == "POST" and form.is_valid():
        try:
            services.update_ticket(
                form.save(commit=False), reporter=form.reporter_data, actor=request.user
            )
        except ValidationError as error:
            add_service_errors(form, error)
        else:
            messages.success(request, f"Saved {ticket.number}.")
            return redirect(ticket)
    context = {"form": form, "ticket": ticket, "asset_tags": _asset_tags()}
    return render(request, "tickets/ticket_form.html", context)


@require_GET
@requires(Action.VIEW_TICKETS)
def similar(request):
    """The panel of past faults that updates while someone types."""

    def number(name):
        value = request.GET.get(name, "")
        return int(value) if value.isdigit() else None

    text = request.GET.get("summary", "")[:400]
    tag = request.GET.get("asset", "").strip()
    asset = Asset.objects.filter(tag=tag).first() if tag else None
    matches = find_similar(
        text,
        asset_id=asset.pk if asset else None,
        room_id=number("room"),
        category_id=number("category"),
    )
    context = {"matches": matches, "text": text.strip(), "in_form": "in_form" in request.GET}
    return render(request, "tickets/_similar.html", context)


@requires(Action.LOG_RESET)
def reset_create(request):
    form = ResetForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            ticket = services.log_reset(
                reset=form.save(commit=False),
                reporter_type=form.cleaned_data["reporter_type"],
                reporter=form.reporter_data,
                actor=request.user,
            )
        except ValidationError as error:
            add_service_errors(form, error)
        else:
            messages.success(request, f"Reset logged as {ticket.number}.")
            return redirect("reset_create" if "another" in request.POST else ticket)
    return render(request, "tickets/reset_form.html", {"form": form})


@require_POST
@requires(Action.RESOLVE_TICKET)
def ticket_resolve(request, pk):
    """Save a diagnosis so far, or resolve. Incidents and other tickets need different things."""
    ticket = _get_ticket(pk)
    form_class = DiagnosisForm if ticket.is_incident else ResolveRequestForm
    form = form_class(request.POST, instance=ticket)
    if not form.is_valid():
        return _render_detail(request, _get_ticket(pk), resolve_form=form)

    values = dict(form.cleaned_data)
    resolved_at = values.pop("resolved_at")
    try:
        if not ticket.is_incident:
            services.resolve_request(ticket, actor=request.user, resolved_at=resolved_at, **values)
        elif "save" in request.POST:
            services.save_diagnosis(ticket, diagnosis=values)
            messages.success(request, "Saved what is known so far.")
            return redirect(ticket)
        else:
            services.resolve_incident(
                ticket, diagnosis=values, actor=request.user, resolved_at=resolved_at
            )
    except ValidationError as error:
        add_service_errors(form, error)
        return _render_detail(request, _get_ticket(pk), resolve_form=form)
    messages.success(request, f"Resolved {ticket.number}.")
    return redirect(ticket)


@require_POST
@requires(Action.RESOLVE_TICKET)
def ticket_reopen(request, pk):
    ticket = _get_ticket(pk)
    try:
        services.reopen(ticket)
    except ValidationError as error:
        messages.error(request, " ".join(error.messages))
    else:
        messages.success(request, f"Reopened {ticket.number}.")
    return redirect(ticket)


@requires(Action.ESCALATE_TICKET)
def ticket_escalate(request, pk):
    ticket = _get_ticket(pk)
    form = EscalationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            services.escalate(
                form.save(commit=False),
                ticket=ticket,
                on_site=form.cleaned_data["on_site"],
                actor=request.user,
            )
        except ValidationError as error:
            add_service_errors(form, error)
        else:
            messages.success(request, f"{ticket.number} is now with Chiromo.")
            return redirect(ticket)
    context = {
        "form": form,
        "title": f"Escalate {ticket.number} to Chiromo",
        "submit": "Escalate",
        "back": ticket,
    }
    return render(request, "form_page.html", context)


@requires(Action.ESCALATE_TICKET)
def ticket_return(request, pk):
    ticket = _get_ticket(pk)
    waiting = ticket.escalations.filter(returned_at__isnull=True).first()
    if waiting is None:
        messages.error(request, f"{ticket.number} is not with Chiromo.")
        return redirect(ticket)
    form = ReturnForm(request.POST or None, instance=waiting)
    if request.method == "POST" and form.is_valid():
        try:
            services.record_return(ticket, **form.cleaned_data)
        except ValidationError as error:
            add_service_errors(form, error)
        else:
            messages.success(request, f"{ticket.number} is back from Chiromo.")
            return redirect(ticket)
    context = {
        "form": form,
        "title": f"{ticket.number} is back from Chiromo",
        "submit": "Record return",
        "back": ticket,
    }
    return render(request, "form_page.html", context)


@require_GET
@requires(Action.EXPORT_TICKETS)
def ticket_export(request):
    """The current list as CSV. Reporter details are never exported."""
    filters = TicketFilterForm(request.GET)
    tickets = filters.apply(
        Ticket.objects.select_related(*LIST_RELATIONS, "captured_by").prefetch_related(
            "escalations"
        )
    )
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="tickets.csv"'
    response.write("﻿")  # tells Excel the file is UTF-8
    writer = csv.writer(response)
    writer.writerow(
        ["Number", "Type", "Category", "Status", "Summary", "Reported by", "Reported at",
         "Captured by", "Captured at", "Handled by", "Asset", "Room", "Scope", "Cause", "Fix",
         "Permanent or workaround", "Resolution", "Resolved at", "Hours with Chiromo"]
    )  # fmt: skip
    count = 0
    for ticket in tickets:
        writer.writerow(
            [_csv_safe(value) for value in (
                ticket.number, ticket.get_type_display(), ticket.category,
                ticket.get_status_display(), ticket.summary, ticket.get_reporter_type_display(),
                _local(ticket.reported_at), ticket.captured_by, _local(ticket.captured_at),
                ticket.handled_by or "", ticket.asset.tag if ticket.asset else "",
                ticket.room or "", ticket.get_scope_display(), ticket.cause, ticket.fix,
                ticket.get_fix_kind_display(), ticket.resolution, _local(ticket.resolved_at),
                round(ticket.time_with_chiromo.total_seconds() / 3600, 1),
            )]
        )  # fmt: skip
        count += 1
    AuditEvent.record(request.user, "Exported tickets", f"{count} tickets")
    return response


def _csv_safe(value) -> str:
    """Stop a spreadsheet from running text that looks like a formula."""
    text = str(value)
    return f"'{text}" if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def _local(moment) -> str:
    return timezone.localtime(moment).strftime("%Y-%m-%d %H:%M") if moment else ""


def _asset_tags():
    return Asset.objects.values_list("tag", "make", "model")


def _get_ticket(pk) -> Ticket:
    relations = (*LIST_RELATIONS, "captured_by", "main_incident", "recurrence_of", "reporter")
    return get_object_or_404(Ticket.objects.select_related(*relations), pk=pk)


def _render_detail(request, ticket: Ticket, resolve_form=None):
    if resolve_form is None and not ticket.is_resolved:
        form_class = DiagnosisForm if ticket.is_incident else ResolveRequestForm
        resolve_form = form_class(instance=ticket)
    matches = []
    if ticket.is_incident and not ticket.is_resolved:
        matches = find_similar(
            f"{ticket.summary} {ticket.evidence}",
            asset_id=ticket.asset_id,
            room_id=ticket.room_id,
            category_id=ticket.category_id,
            limit=3,
        )
    context = {
        "ticket": ticket,
        "matches": matches,
        "resolve_form": resolve_form,
        "reset": getattr(ticket, "reset", None),
        "escalations": ticket.escalations.select_related("escalated_by").prefetch_related(
            "on_site"
        ),
        "duplicates": ticket.duplicates.all(),
        "recurrences": ticket.recurrences.all(),
    }
    return render(request, "tickets/ticket_detail.html", context)
