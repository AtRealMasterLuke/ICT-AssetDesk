"""Fill the database with sample accounts and invented rooms, assets and tickets.

USE_ADMIN_DB=1 DEMO_PASSWORD=... python manage.py seed_demo [--reset]
"""

import os
from datetime import timedelta

from django.apps import apps
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.utils import timezone

from accounts.models import Role, User
from assets.models import Asset, AssetMove, AssetStatus, AssetType, Room
from tickets.models import (
    AccountKind,
    Category,
    Channel,
    Escalation,
    FixKind,
    IdentityCheck,
    PasswordReset,
    Reporter,
    ReporterType,
    Scope,
    Status,
    Ticket,
)

PEOPLE = [
    ("officer", "Nick", "", Role.OFFICER),
    ("intern1", "Luke", "", Role.INTERN),
    ("intern2", "Serah", "", Role.INTERN),
    ("viewer", "David", "Demo", Role.VIEWER),
]
ROOMS = [
    ("Law Library", 1, "law"), ("Moot Court", 2, "law"), ("Arts Lab", 3, "arts"),
    ("Lecture Room 3B", 3, "arts"), ("Business Lab", 4, "business"),
    ("Lecture Room 5A", 5, "business"), ("Server Room", 6, "shared"), ("ICT Office", 6, "shared"),
]  # fmt: skip
# tag, type, make, model, room, status
ASSETS = [
    ("MSA-PC-001", "Desktop computer", "Contoso", "Desk 100", "Arts Lab", "in_use"),
    ("MSA-PC-002", "Desktop computer", "Contoso", "Desk 100", "Arts Lab", "in_use"),
    ("MSA-PC-003", "Desktop computer", "Contoso", "Desk 100", "Business Lab", "in_use"),
    ("MSA-LT-001", "Laptop", "Fabrikam", "Lite 14", "ICT Office", "in_store"),
    ("MSA-PR-001", "Printer", "Northwind", "Laser 20", "Law Library", "in_use"),
    ("MSA-PR-002", "Printer", "Northwind", "Laser 20", "ICT Office", "in_use"),
    ("MSA-SC-001", "Scanner", "Northwind", "Scan 5", "ICT Office", "under_repair"),
    ("MSA-PJ-001", "Projector", "Fabrikam", "Beam 3", "Lecture Room 3B", "in_use"),
    ("MSA-PJ-002", "Projector", "Fabrikam", "Beam 3", "Lecture Room 5A", "in_use"),
    ("MSA-AP-001", "Access point", "Litware", "Air 6", "Law Library", "in_use"),
    ("MSA-AP-002", "Access point", "Litware", "Air 6", "Arts Lab", "in_use"),
    ("MSA-AP-003", "Access point", "Litware", "Air 6", "Business Lab", "in_use"),
    ("MSA-SW-001", "Switch", "Litware", "Core 24", "Server Room", "in_use"),
    ("MSA-RT-001", "Router", "Litware", "Edge 1", "Server Room", "in_use"),
]
# days ago, hours to fix, category, asset tag, symptom, scope, evidence, cause, fix, test, kind
FAULTS = [
    (58, 5, "Access point or switch fault", "MSA-AP-002",
     "Laptops join the Wi-Fi but get no IP address", Scope.ACCESS_POINT,
     "Several laptops show a 169.254 address. Cable connections on the same floor work.",
     "The access point lost its VLAN setting after a power cut.",
     "Restarted the access point from the switch port and reapplied its saved profile.",
     "Three laptops and a phone got addresses and opened the portal.", FixKind.WORKAROUND),
    (41, 3, "Access point or switch fault", "MSA-AP-003",
     "Students in the lab cannot get an IP address on Wi-Fi", Scope.FLOOR,
     "Every device on the floor failed, on two access points. The DHCP scope was 100% used.",
     "DHCP had run out of addresses because leases lasted eight days.",
     "Shortened the lease time to eight hours and cleared expired leases.",
     "Forty devices connected during the next class.", FixKind.PERMANENT),
    (35, 1, "Printer or scanner fault", "MSA-PR-001",
     "Printer says paper jam but there is no paper stuck", Scope.DEVICE,
     "The jam light stays on with the trays empty.",
     "A torn strip of paper was covering the exit sensor.",
     "Opened the rear door and removed the strip from the sensor.",
     "Printed ten pages on both sides.", FixKind.PERMANENT),
    (28, 2, "Projector or AV fault", "MSA-PJ-001",
     "Projector shows No signal when the laptop is plugged in", Scope.DEVICE,
     "Works with a second laptop and the same cable.",
     "The laptop was set to its own screen only.",
     "Switched the laptop to duplicate its display.",
     "The lecturer opened their slides on the projector.", FixKind.PERMANENT),
    (22, 1, "Personal device cannot get online", None,
     "Phone connects to Wi-Fi but says no internet", Scope.DEVICE,
     "Other phones beside it work. The date on the phone was a year behind.",
     "The wrong date made the sign-in page's certificate look invalid.",
     "Set the phone's date and time to automatic.",
     "The portal opened on the phone.", FixKind.PERMANENT),
    (15, 2, "Computer fault", "MSA-PC-001",
     "Computer is very slow to start and freezes", Scope.DEVICE,
     "Disk activity stays at 100% and the health check reports bad sectors.",
     "The hard disk is failing.",
     "Replaced the disk with an SSD and reinstalled the operating system.",
     "Started in under 30 seconds, five times in a row.", FixKind.PERMANENT),
    (9, 1, "Personal device cannot get online", None,
     "Laptop asks for the Wi-Fi password again and again", Scope.DEVICE,
     "The same account signs in on the portal.",
     "The laptop kept an old saved password after a reset.",
     "Forgot the network on the laptop and joined it again.",
     "Stayed connected for ten minutes.", FixKind.PERMANENT),
]  # fmt: skip
CHIROMO_FAULT = (
    "No internet anywhere on campus", "Router lights are normal but nothing outside responds, "
    "even by cable.", "The router's outside link had stopped passing traffic.",
    "Chiromo reset the outside interface over the console session.",
    "Opened the portal and email from two floors.",
)  # fmt: skip


class Command(BaseCommand):
    help = "Create invented sample data, so the demo never holds real assets or reporters."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Delete everything first.")

    def handle(self, *, reset, **options):
        password = os.environ.get("DEMO_PASSWORD")
        if not password:
            raise CommandError("Set DEMO_PASSWORD for the sample logins.")
        if reset:
            self._empty_tables()
        elif User.objects.exists():
            self.stdout.write("There is already data here. Use --reset to start again.")
            return
        with transaction.atomic():
            self._seed(password)
        self.stdout.write(self.style.SUCCESS("Sample data created."))

    def _empty_tables(self):
        """Needs the administrator connection: the app's own user is refused."""
        keep = {"django_migrations", "django_content_type", "tickets_category"}
        with connection.cursor() as cursor:
            cursor.execute("SET FOREIGN_KEY_CHECKS = 0")
            for model in apps.get_models(include_auto_created=True):
                if model._meta.db_table not in keep:
                    cursor.execute(f"DELETE FROM {connection.ops.quote_name(model._meta.db_table)}")  # noqa: S608
            cursor.execute("SET FOREIGN_KEY_CHECKS = 1")

    def _seed(self, password):
        self.now = timezone.now().replace(second=0, microsecond=0)
        self.people = {
            username: User.objects.create_user(
                username,
                password=password,
                first_name=first,
                last_name=last,
                role=role,
                access_ends_on=timezone.localdate() + timedelta(days=180)
                if role == Role.INTERN
                else None,
            )
            for username, first, last, role in PEOPLE
        }
        self.categories = {item.name: item for item in Category.objects.all()}
        self._seed_assets()
        for number, fault in enumerate(FAULTS):
            self._resolved_fault(number, *fault)
        self._chiromo_outage()
        self._resets()
        self._open_work()

    def _seed_assets(self):
        rooms = {
            name: Room.objects.create(name=name, floor=floor, faculty=faculty)
            for name, floor, faculty in ROOMS
        }
        self.rooms = rooms
        self.assets = {}
        for number, (tag, kind, make, model, room, status) in enumerate(ASSETS, start=1):
            self.assets[tag] = Asset.objects.create(
                tag=tag,
                serial=f"DEMO{number:05d}",
                asset_type=AssetType.objects.get_or_create(name=kind)[0],
                make=make,
                model=model,
                room=rooms[room],
                status=status,
                entered_by=self.people["officer"],
            )
        moved = self.assets["MSA-PJ-002"]
        AssetMove.objects.create(
            asset=moved,
            from_room=rooms["Moot Court"],
            to_room=moved.room,
            reason="Needed for evening classes",
            moved_by=self.people["officer"],
        )
        old = Asset.objects.create(
            tag="MSA-PC-000",
            serial="DEMO00000",
            asset_type=AssetType.objects.get(name="Desktop computer"),
            make="Contoso",
            model="Desk 50",
            room=rooms["ICT Office"],
            entered_by=self.people["officer"],
        )
        old.status, old.retired_reason = AssetStatus.RETIRED, "Motherboard failed, not repairable"
        old.save()

    def _ticket(self, *, category, summary, reported_at, reporter="Sample Person", **fields):
        category = self.categories[category]
        fields.setdefault("captured_by", self.people["intern1"])
        fields.setdefault("reporter_type", ReporterType.STUDENT)
        if fields.get("asset"):
            fields.setdefault("room", fields["asset"].room)
        ticket = Ticket(
            category=category,
            type=category.ticket_type,
            summary=summary,
            reported_at=reported_at,
            captured_at=reported_at + timedelta(minutes=4),
            **fields,
        )
        ticket.full_clean()
        ticket.save()
        Reporter.objects.create(ticket=ticket, name=reporter, reference=f"DEMO/{ticket.pk:03d}")
        return ticket

    def _resolved_fault(self, number, days, hours, category, tag, summary, scope, evidence, cause,
                        fix, tested_how, fix_kind):  # fmt: skip
        reported_at = self.now - timedelta(days=days, hours=2)
        reporters = list(ReporterType.values)
        return self._ticket(
            category=category,
            summary=summary,
            reported_at=reported_at,
            reporter_type=reporters[number % len(reporters)],
            asset=self.assets.get(tag),
            personal_device="" if tag else "Own phone or laptop",
            handled_by=self.people["officer" if number % 2 else "intern1"],
            scope=scope,
            evidence=evidence,
            cause=cause,
            fix=fix,
            tested_how=tested_how,
            fix_kind=fix_kind,
            status=Status.RESOLVED,
            resolved_at=reported_at + timedelta(hours=hours),
        )

    def _chiromo_outage(self):
        summary, evidence, cause, fix, tested_how = CHIROMO_FAULT
        reported_at = self.now - timedelta(days=12, hours=6)
        main = self._ticket(
            category="Access point or switch fault",
            summary=summary,
            reported_at=reported_at,
            reporter_type=ReporterType.NON_TEACHING,
            asset=self.assets["MSA-RT-001"],
            handled_by=self.people["officer"],
            scope=Scope.CAMPUS,
            evidence=evidence,
            cause=cause,
            fix=fix,
            tested_how=tested_how,
            fix_kind=FixKind.PERMANENT,
            status=Status.RESOLVED,
            resolved_at=reported_at + timedelta(hours=5),
        )
        visit = Escalation.objects.create(
            ticket=main,
            escalated_by=self.people["officer"],
            escalated_at=reported_at + timedelta(hours=1),
            contact="Network team",
            channel=Channel.ANYDESK,
            what_was_done="Checked the router over the console, then reset the outside interface.",
            result="Internet came back.",
            returned_at=reported_at + timedelta(hours=4),
        )
        visit.on_site.set([self.people["officer"], self.people["intern1"]])
        for place in ("Law Library", "Business Lab"):
            self._ticket(
                category="Access point or switch fault",
                summary="The internet is down",
                reported_at=reported_at + timedelta(minutes=20),
                room=self.rooms[place],
                handled_by=self.people["intern1"],
                main_incident=main,
                status=Status.RESOLVED,
                resolution=f"Fixed with {main.number}",
                resolved_at=main.resolved_at,
            )

    def _resets(self):
        for days, account, check, note in (
            (6, AccountKind.AD, IdentityCheck.SCHOOL_ID, ""),
            (4, AccountKind.EMAIL, IdentityCheck.STAFF_ID, ""),
            (2, AccountKind.AD, IdentityCheck.REG_NUMBER,
             "Lost ID. Confirmed name and course against the class list."),
        ):  # fmt: skip
            at = self.now - timedelta(days=days)
            ticket = self._ticket(
                category="Password reset",
                summary=f"Password reset: {account.label}",
                reported_at=at,
                handled_by=self.people["intern1"],
                status=Status.RESOLVED,
                resolved_at=at + timedelta(minutes=2),
                resolution=f"Identity checked with {check.label}, then reset.",
            )
            PasswordReset.objects.create(
                ticket=ticket, account=account, identity_check=check, fallback_note=note
            )

    def _open_work(self):
        def hours(number):
            return self.now - timedelta(hours=number)

        self._ticket(
            category="Access point or switch fault",
            summary="Machines in the Arts Lab are not getting IP addresses",
            reported_at=hours(2),
            asset=self.assets["MSA-AP-002"],
            reporter_type=ReporterType.TEACHING,
        )
        domain = self._ticket(
            category="Access point or switch fault",
            summary="Nobody can sign in, the domain is not responding",
            reported_at=hours(4),
            reporter_type=ReporterType.NON_TEACHING,
            handled_by=self.people["officer"],
            scope=Scope.CAMPUS,
            status=Status.ESCALATED,
        )
        visit = Escalation.objects.create(
            ticket=domain,
            escalated_by=self.people["officer"],
            escalated_at=hours(3),
            contact="Systems team",
            channel=Channel.PHONE,
        )
        visit.on_site.set([self.people["officer"]])
        self._ticket(
            category="Operating system setup",
            summary="Set up the operating system on a store laptop",
            reported_at=hours(26),
            asset=self.assets["MSA-LT-001"],
            reporter_type=ReporterType.NON_TEACHING,
            handled_by=self.people["intern2"],
        )
        self._ticket(
            category="Asset record is wrong",
            summary="MSA-PC-003 is now in the Law Library, not the Business Lab",
            reported_at=hours(20),
            asset=self.assets["MSA-PC-003"],
            reporter_type=ReporterType.NON_TEACHING,
        )
        self._ticket(
            category="Event AV support",
            summary="Projector and microphones for a guest lecture",
            reported_at=hours(8),
            room=self.rooms["Lecture Room 5A"],
            reporter_type=ReporterType.TEACHING,
            handled_by=self.people["intern1"],
        )
