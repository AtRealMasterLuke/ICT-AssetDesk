"""Assets, privacy, accounts, sensitive text, exports and the audit page."""

import csv
import io
from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone

from accounts.models import Role, User
from assets import services as asset_services
from assets.models import Asset, AssetStatus
from audit.models import AuditEvent
from core.models import SiteSettings
from core.sensitive import refuse_sensitive_text
from tickets import services
from tickets.models import Escalation, Ticket

# Assets


def test_serials_are_unique_whatever_the_spacing_or_case(asset):
    twin = Asset(
        tag="OTHER", serial=" sn1 ", asset_type=asset.asset_type, make="A", model="B",
        room=asset.room,
    )  # fmt: skip
    with pytest.raises(ValidationError):
        asset_services.add_asset(twin, actor=asset.entered_by)


def test_a_move_is_recorded(asset, rooms, officer):
    asset_services.move_asset(asset, to_room=rooms[1], reason="Evening class", actor=officer)
    asset.refresh_from_db()
    move = asset.moves.get()
    assert (move.from_room, move.to_room, move.moved_by) == (rooms[0], rooms[1], officer)
    assert asset.room == rooms[1]


def test_retiring_needs_a_reason_and_is_final(asset, rooms, officer):
    with pytest.raises(ValidationError):
        asset_services.retire_asset(asset, reason=" ")
    asset_services.retire_asset(asset, reason="Burnt out")
    with pytest.raises(ValidationError):
        asset_services.move_asset(asset, to_room=rooms[1], reason="", actor=officer)
    assert Asset.objects.get(pk=asset.pk).status == AssetStatus.RETIRED


def test_entered_by_and_when_come_from_the_server(sign_in, officer, asset):
    sign_in(officer).post(
        reverse("asset_create"),
        {
            "tag": "a-2", "serial": "s-2", "asset_type": asset.asset_type_id, "make": "A",
            "model": "B", "room": asset.room_id, "status": "in_use", "entered_at": "2001-01-01",
        },
    )  # fmt: skip
    added = Asset.objects.get(tag="A-2")
    assert added.entered_by == officer
    assert timezone.now() - added.entered_at < timedelta(minutes=1)


# Accounts


def test_an_intern_is_locked_out_the_day_after_access_ends(sign_in, intern):
    client = sign_in(intern)
    assert client.get(reverse("home")).status_code == 200
    User.objects.filter(pk=intern.pk).update(
        access_ends_on=timezone.localdate() - timedelta(days=1)
    )
    assert client.get(reverse("home"))["Location"].startswith(reverse("login"))


def test_an_ended_account_cannot_sign_in(client, intern):
    intern.access_ends_on = timezone.localdate() - timedelta(days=1)
    intern.set_password("a-long-test-password")
    intern.save()
    details = {"username": intern.username, "password": "a-long-test-password"}
    assert client.post(reverse("login"), details).status_code == 200  # the form again


def test_an_officer_cannot_lock_themselves_out(sign_in, officer):
    sign_in(officer).post(
        reverse("user_edit", args=[officer.pk]),
        {"username": officer.username, "first_name": "A", "last_name": "B", "role": "viewer"},
    )
    officer.refresh_from_db()
    assert officer.role == Role.OFFICER


def test_a_new_intern_needs_an_end_date(sign_in, officer):
    details = {
        "username": "newbie", "first_name": "N", "last_name": "B", "role": "intern",
        "is_active": "on", "password1": "a-long-test-password", "password2": "a-long-test-password",
    }  # fmt: skip
    client = sign_in(officer)
    client.post(reverse("user_create"), details)
    assert not User.objects.filter(username="newbie").exists()
    ends = timezone.localdate().isoformat()
    response = client.post(reverse("user_create"), details | {"access_ends_on": ends})
    assert response.status_code == 302
    assert User.objects.get(username="newbie").check_password("a-long-test-password")


def test_signing_in_works_and_leaves_no_audit_noise(client, officer):
    officer.set_password("a-long-test-password")
    officer.save()
    versions = officer.history.count()
    details = {"username": officer.username, "password": "a-long-test-password"}
    assert client.post(reverse("login"), details).status_code == 302
    assert officer.history.count() == versions


# Privacy


def test_reporter_details_are_removed_after_the_period(resolved):
    SiteSettings.load()
    SiteSettings.objects.update(reporter_retention_days=30)
    assert services.clear_old_reporters() == 0
    Ticket.objects.filter(pk=resolved.pk).update(
        reported_at=timezone.now() - timedelta(days=40),
        resolved_at=timezone.now() - timedelta(days=31),
    )
    assert services.clear_old_reporters() == 1
    reporter = resolved.reporter
    reporter.refresh_from_db()
    assert (reporter.name, reporter.reference, reporter.contact) == ("", "", "")
    assert reporter.removed_at


def test_history_never_holds_reporter_details(incident, officer, sign_in):
    services.update_ticket(
        Ticket.objects.get(pk=incident.pk),
        reporter={"name": "Someone Else", "reference": "Y/2", "contact": ""},
        actor=officer,
    )
    page = sign_in(officer).get(reverse("audit_log")).content.decode()
    assert "Changed reporter details" in page
    for private in ("Someone Else", "Invented Person", "Y/2", "X/1"):
        assert private not in page
    assert not any("Invented" in str(row) for row in incident.history.values())


def test_a_viewer_never_sees_reporters_in_lists_or_search(sign_in, people, resolved):
    client = sign_in(people[Role.VIEWER])
    for url in (
        reverse("home"),
        reverse("ticket_list"),
        reverse("ticket_similar") + "?summary=ip+address",
        reverse("ticket_detail", args=[resolved.pk]),
    ):
        assert "Invented Person" not in client.get(url).content.decode()


def test_the_export_has_no_reporter_and_is_audited(sign_in, intern, log):
    log(summary="=HYPERLINK(1)")
    response = sign_in(intern).get(reverse("ticket_export"))
    text = response.content.decode("utf-8-sig")
    rows = list(csv.DictReader(io.StringIO(text)))
    assert rows[0]["Summary"] == "'=HYPERLINK(1)"
    assert "Invented Person" not in text
    assert AuditEvent.objects.get().action == "Exported tickets"


# Text that must not be stored


@pytest.mark.parametrize(
    "text",
    [
        "Password: Summer2026!",
        "reset, password is Welcome123",
        "new pwd=abc12345",
        "changed the password to Chang3me",
        "enable secret 5 $1$abc",
        "snmp-server community public RO",
        "username admin password 7 0822455D0A16",
        "Anydesk 123 456 789",
        "AnyDesk ID: 1234567890",
    ],
)
def test_secrets_are_refused(text):
    with pytest.raises(ValidationError):
        refuse_sensitive_text(text)


@pytest.mark.parametrize(
    "text",
    [
        "Forgot the password to the portal",
        "Password is not working on Wi-Fi",
        "Password was expired",
        "The laptop kept an old saved password after a reset",
        "Chiromo connected with AnyDesk for 20 minutes",
        "AnyDesk session from 10:15 to 11:40",
        "Interface Gi0/1 is down, VLAN 20",
        "Address 169.254.10.20 on three laptops",
        "Called 0712 345 678 about the router",
    ],
)
def test_ordinary_notes_are_accepted(text):
    refuse_sensitive_text(text)


def test_a_secret_in_a_diagnosis_is_not_saved(incident):
    with pytest.raises(ValidationError):
        services.save_diagnosis(incident, diagnosis={"fix": "Password: Summer2026!"})
    assert Ticket.objects.get(pk=incident.pk).fix == ""


# Audit page


def test_the_audit_page_shows_who_changed_what(sign_in, officer, asset):
    client = sign_in(officer)
    client.post(
        reverse("asset_edit", args=[asset.pk]),
        {
            "tag": asset.tag, "serial": asset.serial, "asset_type": asset.asset_type_id,
            "make": "Contoso", "model": asset.model, "status": "in_use",
        },
    )  # fmt: skip
    page = client.get(reverse("audit_log") + f"?record=Asset&number={asset.pk}").content.decode()
    assert "Litware" in page
    assert "Contoso" in page
    assert str(officer) in page


def test_the_audit_page_shows_status_changes_in_words(sign_in, officer, intern, incident):
    visit = Escalation(contact="Network team", channel="anydesk")
    services.escalate(visit, ticket=incident, on_site=[intern, officer], actor=intern)
    client = sign_in(officer)
    page = client.get(reverse("audit_log"), {"record": "Ticket", "number": incident.pk})
    assert "Status: <del>Open</del> to <ins>With Chiromo</ins>" in page.content.decode()
    page = client.get(reverse("audit_log"), {"record": "Escalation"}).content.decode()
    assert f"<ins>{intern}, {officer}</ins>" in page


def test_the_audit_page_shows_local_times_and_empty_people(sign_in, officer, resolved):
    page = sign_in(officer).get(reverse("audit_log"), {"record": "Ticket"}).content.decode()
    when = timezone.localtime(resolved.resolved_at).strftime("%d %b %Y %H:%M")
    assert f"Resolved at: <del>empty</del> to <ins>{when}</ins>" in page
    assert "Handled by: <del>empty</del>" in page
    assert "Deleted user" not in page
