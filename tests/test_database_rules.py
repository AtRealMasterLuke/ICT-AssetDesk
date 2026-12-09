"""The database itself refuses bad data and changes to history, whatever the app does."""

import pymysql
import pytest
from django.db import DatabaseError, connection, transaction
from django.utils import timezone

from audit.services import append_only_models
from core.management.commands.secure_database import (
    checks_are_enforced,
    missing_checks,
    revoke_statements,
    secure,
)
from tickets.models import PasswordReset, Ticket

APP_USER, APP_PASSWORD = "ict_test_app", "only-for-tests"
# "You may not": a typo in the SQL gives a different code, so it cannot pass as a refusal.
NOT_PERMITTED = {1044, 1045, 1142, 1227, 1410, 8121}
HISTORY_TABLES = sorted(model._meta.db_table for model in append_only_models())

pytestmark = pytest.mark.django_db


@pytest.fixture(scope="module")
def as_app(django_db_setup, django_db_blocker):
    """Run raw SQL as the restricted user, on its own connection, and always roll back."""
    with django_db_blocker.unblock():
        params = connection.get_connection_params()
        # Without a database test in the run, pytest-django leaves the real database selected.
        assert params["database"].startswith("test_"), "Refusing to attack a real database"
        secure(APP_USER, APP_PASSWORD)
        link = pymysql.connect(
            host=params["host"],
            port=params["port"],
            user=APP_USER,
            password=APP_PASSWORD,
            database=params["database"],
        )

        def run(sql):
            try:
                with link.cursor() as cursor:
                    cursor.execute(sql)
            finally:
                link.rollback()

        yield run
        link.close()
        with connection.cursor() as cursor:
            cursor.execute("DROP USER %s@'%%'", [APP_USER])


def _not_permitted(run, sql):
    with pytest.raises(pymysql.Error) as error:
        run(sql)
    assert error.value.args[0] in NOT_PERMITTED, error.value


def test_history_tables_are_found():
    assert "assets_historicalasset" in HISTORY_TABLES
    assert "tickets_historicalticket" in HISTORY_TABLES
    assert "assets_assetmove" in HISTORY_TABLES
    assert "audit_auditevent" in HISTORY_TABLES
    assert len(HISTORY_TABLES) == 10


@pytest.mark.parametrize("table", HISTORY_TABLES)
@pytest.mark.parametrize(
    "attack",
    [
        "DELETE FROM {0}",
        "TRUNCATE TABLE {0}",
        "DROP TABLE {0}",
        "ALTER TABLE {0} ADD COLUMN tampered INT",
        "REPLACE INTO {0} SELECT * FROM {0}",
    ],
)
def test_history_cannot_be_destroyed(as_app, table, attack):
    _not_permitted(as_app, attack.format(table))


@pytest.mark.parametrize("table", HISTORY_TABLES)
def test_history_cannot_be_edited(as_app, table):
    column = _first_column(table)
    _not_permitted(as_app, f"UPDATE {table} SET {column} = {column}")


def _first_column(table):
    return next(
        model._meta.pk.column for model in append_only_models() if model._meta.db_table == table
    )


@pytest.mark.parametrize(
    "attack",
    [
        "DELETE FROM assets_asset",
        "DELETE FROM tickets_ticket",
        "DELETE FROM accounts_user",
        "DROP TABLE tickets_ticket",
        "CREATE TABLE sneaky (id INT)",
        "GRANT ALL ON *.* TO 'ict_test_app'@'%'",
        "UPDATE django_migrations SET name = name",
    ],
)
def test_the_app_user_cannot_do_this(as_app, attack):
    _not_permitted(as_app, attack)


@pytest.mark.parametrize(
    "allowed",
    [
        "SELECT * FROM tickets_historicalticket",
        "UPDATE assets_asset SET make = make",
        "UPDATE tickets_reporter SET name = name",
        "DELETE FROM django_session",
        "INSERT INTO audit_auditevent (at, action, target) VALUES (NOW(), 'x', '')",
    ],
)
def test_the_app_user_can_still_do_its_job(as_app, allowed):
    as_app(allowed)


def test_checks_are_switched_on():
    assert checks_are_enforced()
    assert missing_checks() == []


def _refused(sql, *params):
    with pytest.raises(DatabaseError), transaction.atomic(), connection.cursor() as cursor:
        cursor.execute(sql, params)


def test_database_refuses_bad_assets(asset):
    _refused("UPDATE assets_room SET floor = 10")
    _refused("UPDATE assets_room SET floor = 200")
    _refused("UPDATE assets_asset SET status = 'retired'")
    _refused("UPDATE assets_asset SET room_id = 999999")
    _refused(
        "INSERT INTO assets_asset (tag, serial, make, model, status, retired_reason, entered_at,"
        " asset_type_id, room_id, entered_by_id) SELECT 'OTHER', serial, make, model, status, '',"
        " entered_at, asset_type_id, room_id, entered_by_id FROM assets_asset"
    )


def test_database_refuses_unexplained_resolutions(incident):
    now = timezone.now().replace(tzinfo=None)
    _refused("UPDATE tickets_ticket SET status = 'resolved'")
    _refused("UPDATE tickets_ticket SET status = 'resolved', resolved_at = %s", now)
    _refused("UPDATE tickets_ticket SET resolved_at = %s", now)


def test_database_refuses_impossible_times(resolved):
    _refused("UPDATE tickets_ticket SET resolved_at = '2000-01-01'")
    _refused("UPDATE tickets_ticket SET reported_at = '2100-01-01', resolved_at = '2100-01-02'")


def test_database_refuses_an_intern_without_an_end_date(intern):
    _refused("UPDATE accounts_user SET access_ends_on = NULL WHERE id = %s", intern.pk)


def test_database_refuses_a_reset_without_proof(incident):
    reset = PasswordReset(ticket=incident, account="ad", identity_check="reg_number")
    with pytest.raises(DatabaseError), transaction.atomic():
        reset.save()
    reset.identity_check = ""
    with pytest.raises(DatabaseError), transaction.atomic():
        reset.save()
    assert Ticket.objects.filter(reset__isnull=False).count() == 0


def test_text_is_compared_without_case(asset):
    assert type(asset).objects.filter(serial="sn1").exists()
    assert type(asset).objects.filter(make__icontains="LITW").exists()


def test_revokes_name_only_what_the_user_holds():
    grants = [
        "GRANT USAGE ON *.* TO 'app'@'%'",
        "GRANT SELECT,INSERT ON `ict`.`audit_auditevent` TO 'app'@'%'",
        "GRANT DELETE ON `ict`.`tickets_ticket` TO 'app'@'%' WITH GRANT OPTION",
    ]
    assert revoke_statements(grants) == [
        "REVOKE SELECT,INSERT ON `ict`.`audit_auditevent` FROM 'app'@'%'",
        "REVOKE DELETE ON `ict`.`tickets_ticket` FROM 'app'@'%'",
    ]


def test_running_again_takes_away_extra_privileges():
    database = connection.settings_dict["NAME"]
    assert database.startswith("test_"), "Refusing to change a real database's users"
    user = "ict_test_rerun"
    try:
        secure(user, APP_PASSWORD)
        with connection.cursor() as cursor:
            cursor.execute(f"GRANT DELETE ON `{database}`.`audit_auditevent` TO %s@'%%'", [user])
        secure(user, APP_PASSWORD)
        with connection.cursor() as cursor:
            cursor.execute("SHOW GRANTS FOR %s@'%%'", [user])
            grants = [row[0] for row in cursor.fetchall()]
        audit = [grant for grant in grants if "`audit_auditevent`" in grant]
        assert len(audit) == 1 and "DELETE" not in audit[0], grants
    finally:
        with connection.cursor() as cursor:
            cursor.execute("DROP USER IF EXISTS %s@'%%'", [user])
