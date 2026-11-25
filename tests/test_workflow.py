from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from tests.conftest import DIAGNOSIS
from tickets import services
from tickets.models import (
    DIAGNOSIS_FIELDS,
    Category,
    Channel,
    Escalation,
    IdentityCheck,
    PasswordReset,
    Status,
    Ticket,
)

REPORTER = {"name": "Invented", "reference": "X/9"}


def send(ticket, actor, *, channel=Channel.PHONE, on_site=(), at=None):
    visit = Escalation(contact="Network team", channel=channel)
    if at:
        visit.escalated_at = at
    return services.escalate(visit, ticket=ticket, on_site=list(on_site), actor=actor)


def bring_back(ticket, at=None):
    return services.record_return(
        ticket, what_was_done="Reset it", result="Works", returned_at=at or timezone.now()
    )


# Faults


@pytest.mark.parametrize("missing", DIAGNOSIS_FIELDS)
def test_an_incident_needs_every_part_of_its_diagnosis(incident, intern, missing):
    with pytest.raises(ValidationError) as error:
        services.resolve_incident(incident, diagnosis=DIAGNOSIS | {missing: "  "}, actor=intern)
    assert missing in error.value.message_dict
    assert Ticket.objects.get(pk=incident.pk).status == Status.OPEN


def test_a_resolved_incident_records_who_and_when(resolved, intern):
    assert resolved.status == Status.RESOLVED
    assert resolved.handled_by == intern
    assert resolved.resolved_at <= timezone.now()


def test_a_fault_during_an_outage_can_be_logged_later_with_its_real_time(log, intern):
    ticket = log(reported_at=timezone.now() - timedelta(days=2))
    fixed_at = timezone.now() - timedelta(days=1)
    services.resolve_incident(ticket, diagnosis=DIAGNOSIS, actor=intern, resolved_at=fixed_at)
    ticket.refresh_from_db()
    assert ticket.resolved_at == fixed_at
    assert ticket.captured_at > ticket.resolved_at


def test_times_cannot_be_impossible(incident, intern, log):
    for wrong in (timezone.now() + timedelta(hours=1), incident.reported_at - timedelta(hours=1)):
        with pytest.raises(ValidationError):
            services.resolve_incident(
                incident, diagnosis=DIAGNOSIS, actor=intern, resolved_at=wrong
            )
    with pytest.raises(ValidationError):
        log(reported_at=timezone.now() + timedelta(hours=1))


def test_captured_time_is_set_by_the_server(sign_in, intern, incident):
    client = sign_in(intern)
    client.post(
        reverse("ticket_create"),
        {
            "category": incident.category_id,
            "summary": "Another",
            "reporter_type": "student",
            "reporter_name": "Invented",
            "reported_at": "2026-01-01T08:00",
            "captured_at": "2020-01-01T08:00",
            "captured_by": "1",
        },
    )
    ticket = Ticket.objects.get(summary="Another")
    assert timezone.now() - ticket.captured_at < timedelta(minutes=1)
    assert ticket.captured_by == intern


def test_captured_time_cannot_be_changed_by_code(incident):
    ticket = Ticket.objects.get(pk=incident.pk)
    ticket.captured_at -= timedelta(days=1)
    with pytest.raises(ValueError, match="cannot be changed"):
        ticket.save()


# Outages and repeats


def test_resolving_the_main_incident_resolves_its_other_reports(incident, log, intern):
    other = log(summary="The internet is down", main_incident=incident)
    services.resolve_incident(incident, diagnosis=DIAGNOSIS, actor=intern)
    other.refresh_from_db()
    assert other.status == Status.RESOLVED
    assert incident.number in other.resolution


def test_a_duplicate_is_not_resolved_or_escalated_on_its_own(incident, log, intern):
    other = log(main_incident=incident)
    with pytest.raises(ValidationError):
        services.resolve_incident(other, diagnosis=DIAGNOSIS, actor=intern)
    with pytest.raises(ValidationError):
        send(other, intern)


def test_duplicates_do_not_chain(incident, log):
    other = log(main_incident=incident)
    with pytest.raises(ValidationError):
        log(main_incident=other)


def test_reopening_a_duplicate_makes_it_a_fault_of_its_own(incident, log, intern):
    other = log(main_incident=incident)
    services.resolve_incident(incident, diagnosis=DIAGNOSIS, actor=intern)
    reopened = services.reopen(other)
    assert reopened.status == Status.OPEN
    assert reopened.main_incident is None


def test_a_repeat_must_point_at_a_resolved_incident(incident, log, intern):
    with pytest.raises(ValidationError):
        log(recurrence_of=incident)
    services.resolve_incident(incident, diagnosis=DIAGNOSIS, actor=intern)
    incident.refresh_from_db()
    assert log(recurrence_of=incident) in incident.recurrences.all()


# Chiromo


def test_anydesk_needs_someone_on_site(incident, intern):
    with pytest.raises(ValidationError) as error:
        send(incident, intern, channel=Channel.ANYDESK)
    assert "on_site" in error.value.message_dict
    visit = send(incident, intern, channel=Channel.ANYDESK, on_site=[intern])
    assert list(visit.on_site.all()) == [intern]


def test_several_people_can_be_on_site(incident, intern, officer):
    visit = send(incident, intern, channel=Channel.ANYDESK, on_site=[intern, officer])
    assert visit.on_site.count() == 2


def test_a_ticket_with_chiromo_cannot_be_resolved_or_sent_again(incident, intern):
    send(incident, intern)
    with pytest.raises(ValidationError):
        services.resolve_incident(incident, diagnosis=DIAGNOSIS, actor=intern)
    with pytest.raises(ValidationError):
        send(incident, intern)


def test_waiting_time_is_counted_apart(incident, intern):
    start = incident.reported_at
    send(incident, intern, at=start + timedelta(minutes=30))
    bring_back(incident, at=start + timedelta(minutes=120))
    ticket = services.resolve_incident(
        incident, diagnosis=DIAGNOSIS, actor=intern, resolved_at=start + timedelta(minutes=150)
    )
    assert ticket.time_total == timedelta(minutes=150)
    assert ticket.time_with_chiromo == timedelta(minutes=90)
    assert ticket.time_on_campus == timedelta(minutes=60)


def test_a_return_must_say_what_happened(incident, intern):
    send(incident, intern)
    with pytest.raises(ValidationError):
        services.record_return(incident, what_was_done="", result="", returned_at=timezone.now())


# Resets and requests


def log_reset(actor, **fields):
    reset = PasswordReset(**({"account": "ad", "identity_check": "school_id"} | fields))
    return services.log_reset(reset=reset, reporter_type="student", reporter=REPORTER, actor=actor)


@pytest.mark.parametrize("account", ["ad", "email"])
def test_a_reset_is_opened_and_resolved_in_one_step(intern, account):
    ticket = log_reset(intern, account=account)
    assert ticket.status == Status.RESOLVED
    assert ticket.handled_by == ticket.captured_by == intern


def test_a_reset_needs_an_identity_check(intern):
    with pytest.raises(ValidationError):
        log_reset(intern, identity_check="")
    assert Ticket.objects.count() == 0


def test_a_registration_number_alone_needs_a_note(intern):
    with pytest.raises(ValidationError):
        log_reset(intern, identity_check=IdentityCheck.REG_NUMBER)
    assert log_reset(
        intern, identity_check=IdentityCheck.REG_NUMBER, fallback_note="Lost card, knew the class"
    ).is_resolved


def test_the_reset_form_shows_the_missing_note_beside_its_field(sign_in, intern):
    response = sign_in(intern).post(
        reverse("reset_create"),
        {
            "account": "ad",
            "reporter_type": "student",
            "reporter_name": "Invented",
            "reporter_reference": "X/1",
            "identity_check": "reg_number",
        },
    )
    assert response.status_code == 200
    assert "why no card was shown" in response.content.decode()


def test_requests_need_a_resolution(log, intern):
    ticket = log(category="Operating system setup", summary="Set up a laptop")
    with pytest.raises(ValidationError):
        services.resolve_request(ticket, resolution=" ", actor=intern)
    assert services.resolve_request(ticket, resolution="Installed", actor=intern).is_resolved


def test_a_category_in_use_keeps_its_type(sign_in, officer, incident):
    url = reverse("reference_edit", args=["categories", incident.category_id])
    sign_in(officer).post(url, {"name": "Renamed", "ticket_type": "event", "is_active": "on"})
    category = Category.objects.get(pk=incident.category_id)
    assert (category.name, category.ticket_type) == ("Renamed", "incident")


# Any order of steps


STEPS = st.lists(
    st.sampled_from(["diagnose", "resolve", "half_resolve", "escalate", "return", "reopen"]),
    max_size=12,
)


@settings(
    max_examples=40,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)
@given(steps=STEPS)
def test_no_order_of_steps_breaks_a_ticket(steps, log, intern):
    ticket = log()
    actions = {
        "diagnose": lambda: services.save_diagnosis(ticket, diagnosis={"cause": "Unknown"}),
        "resolve": lambda: services.resolve_incident(ticket, diagnosis=DIAGNOSIS, actor=intern),
        "half_resolve": lambda: services.resolve_incident(
            ticket, diagnosis={"fix": ""}, actor=intern
        ),
        "escalate": lambda: send(ticket, intern),
        "return": lambda: bring_back(ticket),
        "reopen": lambda: services.reopen(ticket),
    }
    for step in steps:
        versions = ticket.history.count()
        try:
            actions[step]()
            succeeded = True
        except ValidationError:
            succeeded = False
        now = Ticket.objects.get(pk=ticket.pk)
        waiting = now.escalations.filter(returned_at__isnull=True).count()
        assert ticket.history.count() == versions + succeeded
        assert (now.status == Status.RESOLVED) == (now.resolved_at is not None)
        assert waiting == (now.status == Status.ESCALATED)
        if now.is_resolved:
            assert all(getattr(now, name) for name in DIAGNOSIS_FIELDS)
        assert now.captured_at == ticket.captured_at
        assert now.time_on_campus >= timedelta()
