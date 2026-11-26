from datetime import timedelta

import pytest
from django.test import Client
from django.utils import timezone

from accounts.models import Role, User
from assets.models import Asset, AssetType, Floor, Room
from tickets import services
from tickets.models import Category, FixKind, ReporterType, Scope, Ticket

DIAGNOSIS = {
    "scope": Scope.ACCESS_POINT,
    "evidence": "Several laptops show a 169.254 address",
    "cause": "The access point lost its VLAN setting",
    "fix": "Reapplied the saved profile",
    "tested_how": "Three laptops got addresses",
    "fix_kind": FixKind.PERMANENT,
}


@pytest.fixture(autouse=True)
def quick_tests(settings):
    """Real password hashing is slow on purpose, and no test here is about hashing."""
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@pytest.fixture
def people(db):
    """One signed-in-able person per role."""
    return {
        role: User.objects.create_user(
            f"test_{role}",
            password="unused",
            first_name=role.title(),
            last_name="Tester",
            role=role,
            access_ends_on=timezone.localdate() if role == Role.INTERN else None,
        )
        for role in Role.values
    }


@pytest.fixture
def officer(people):
    return people[Role.OFFICER]


@pytest.fixture
def intern(people):
    return people[Role.INTERN]


@pytest.fixture
def sign_in():
    def _sign_in(user):
        client = Client()
        client.force_login(user)
        return client

    return _sign_in


@pytest.fixture
def rooms(db):
    return [
        Room.objects.create(name="Lab", floor=Floor.MEZZANINE, faculty="shared"),
        Room.objects.create(name="Library", floor=Floor.GROUND, faculty="shared"),
    ]


@pytest.fixture
def asset(officer, rooms):
    return Asset.objects.create(
        tag="TEST-AP-1",
        serial="SN1",
        asset_type=AssetType.objects.create(name="Access point"),
        make="Litware",
        model="Air 6",
        room=rooms[0],
        entered_by=officer,
    )


@pytest.fixture
def log(intern):
    """Log a ticket the way the app does."""

    def _log(category="Access point or switch fault", **fields):
        fields.setdefault("summary", "Laptops get no IP address")
        fields.setdefault("reporter_type", ReporterType.STUDENT)
        fields.setdefault("reported_at", timezone.now() - timedelta(hours=3))
        ticket = Ticket(category=Category.objects.get(name=category), **fields)
        reporter = {"name": "Invented Person", "reference": "X/1", "contact": "0700 000 000"}
        return services.log_ticket(ticket, reporter=reporter, actor=intern)

    return _log


@pytest.fixture
def incident(log):
    return log()


@pytest.fixture
def resolved(incident, intern):
    return services.resolve_incident(incident, diagnosis=DIAGNOSIS, actor=intern)
