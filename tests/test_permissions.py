"""Every role against every action, with docs/permissions.csv as the answer sheet.

The expected answers come from the table, never from the app's own policy module.
"""

import csv

import pytest
from django.conf import settings
from django.urls import NoReverseMatch, reverse
from django.utils import timezone

from accounts.models import Role
from assets.models import Asset
from core.models import DeletionNotAllowed
from tickets.models import Ticket

with (settings.BASE_DIR / "docs" / "permissions.csv").open() as file:
    TABLE = list(csv.DictReader(file))
CELLS = [(row["action"], role, row[role] == "yes") for row in TABLE for role in Role.values]


@pytest.fixture
def requests(asset, incident, rooms, officer):
    """The real request behind each action. POST bodies are valid, so a refusal is about role."""
    ticket = {
        "category": incident.category_id,
        "summary": "Edited",
        "reporter_type": "student",
        "reporter_name": "Invented",
        "reported_at": timezone.localtime(incident.reported_at).strftime("%Y-%m-%dT%H:%M"),
    }
    reset = {
        "account": "ad",
        "reporter_type": "student",
        "reporter_name": "Invented",
        "reporter_reference": "X/2",
        "identity_check": "school_id",
    }
    new_asset = {
        "tag": "NEW-1",
        "serial": "NEWSERIAL",
        "asset_type": asset.asset_type_id,
        "make": "A",
        "model": "B",
        "room": rooms[0].pk,
        "status": "in_use",
    }
    return {
        "view_assets": ("get", reverse("asset_detail", args=[asset.pk]), {}),
        "add_asset": ("post", reverse("asset_create"), new_asset),
        "edit_asset": ("post", reverse("asset_edit", args=[asset.pk]), new_asset),
        "move_asset": ("post", reverse("asset_move", args=[asset.pk]), {"to_room": rooms[1].pk}),
        "retire_asset": ("post", reverse("asset_retire", args=[asset.pk]), {"reason": "Broken"}),
        "print_asset_label": ("get", reverse("asset_label", args=[asset.pk]), {}),
        "view_tickets": ("get", reverse("ticket_detail", args=[incident.pk]), {}),
        "log_ticket": ("post", reverse("ticket_create"), ticket),
        "edit_ticket": ("post", reverse("ticket_edit", args=[incident.pk]), ticket),
        "resolve_ticket": ("post", reverse("ticket_resolve", args=[incident.pk]), {"save": "1"}),
        "log_reset": ("post", reverse("reset_create"), reset),
        "escalate_ticket": (
            "post",
            reverse("ticket_escalate", args=[incident.pk]),
            {
                "contact": "Network team",
                "channel": "phone",
                "escalated_at": timezone.localtime().strftime("%Y-%m-%dT%H:%M"),
            },
        ),
        "export_tickets": ("get", reverse("ticket_export"), {}),
        "manage_categories": (
            "post",
            reverse("reference_create", args=["categories"]),
            {"name": "New category", "ticket_type": "incident", "is_active": "on"},
        ),
        "manage_places": (
            "post",
            reverse("reference_create", args=["rooms"]),
            {"name": "New room", "floor": 2, "faculty": "law"},
        ),
        "manage_users": ("get", reverse("user_list"), {}),
        "manage_retention": ("post", reverse("retention"), {"reporter_retention_days": 90}),
        "view_audit": ("get", reverse("audit_log"), {}),
    }


# These have no page at all: the test checks that nobody can reach one.
UNREACHABLE = {"delete_asset", "delete_ticket", "change_audit"}


@pytest.mark.parametrize(("action", "role", "allowed"), CELLS)
def test_permission_table(action, role, allowed, people, requests, sign_in, incident):
    client = sign_in(people[role])

    if action in UNREACHABLE:
        assert allowed is False
        with pytest.raises(NoReverseMatch):
            reverse(action)
        return

    if action == "see_reporter":
        page = client.get(reverse("ticket_detail", args=[incident.pk])).content.decode()
        for detail in ("Invented Person", "X/1", "0700 000 000"):
            assert (detail in page) is allowed
        return

    method, url, data = requests[action]
    response = getattr(client, method)(url, data)
    if not allowed:
        assert response.status_code == 403
    elif method == "post":
        # A redirect means the change went through; 200 would be a form with errors.
        assert response.status_code == 302, response.content.decode()
    else:
        assert response.status_code == 200


def test_the_table_and_the_app_list_the_same_actions():
    from accounts.policy import Action

    assert {row["action"] for row in TABLE} - UNREACHABLE == {action.value for action in Action}


def test_every_page_needs_a_login(client, requests):
    for method, url, data in requests.values():
        response = getattr(client, method)(url, data)
        assert response.status_code == 302
        assert response["Location"].startswith(reverse("login"))


OFFICER_PAGES = [
    ("settings", []),
    ("user_create", []),
    ("retention", []),
    ("reference_list", ["categories"]),
    ("reference_list", ["asset-types"]),
    ("reference_create", ["asset-types"]),
]


@pytest.mark.parametrize("role", [Role.INTERN, Role.VIEWER])
@pytest.mark.parametrize(("name", "args"), OFFICER_PAGES)
def test_officer_pages_refuse_everyone_else(name, args, role, people, sign_in):
    assert sign_in(people[role]).get(reverse(name, args=args)).status_code == 403


@pytest.mark.parametrize("name", ["ticket_return", "ticket_reopen"])
def test_viewer_cannot_use_other_ticket_actions(name, people, sign_in, incident):
    client = sign_in(people[Role.VIEWER])
    assert client.post(reverse(name, args=[incident.pk])).status_code == 403


def test_records_cannot_be_deleted_from_code(asset, incident):
    for record in (asset, incident):
        with pytest.raises(DeletionNotAllowed):
            record.delete()
    for model in (Asset, Ticket):
        with pytest.raises(DeletionNotAllowed):
            model.objects.all().delete()
