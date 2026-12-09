"""Create or update the app's restricted database user.

Run as a database administrator after every migration:

    USE_ADMIN_DB=1 APP_DB_PASSWORD=... python manage.py secure_database --app-user ictapp
"""

import os

from django.apps import apps
from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError, connection, transaction
from django.db.models import CheckConstraint

from audit.services import append_only_models
from tickets.models import Escalation

CHECK_VIOLATED = 3819


def table_privileges() -> dict[str, str]:
    """What the app may do to each table. Everything else is refused by the database."""
    append_only = {model._meta.db_table for model in append_only_models()}
    # Only sign-in sessions and the list of people on site are ever removed.
    removable = {"django_session", Escalation.on_site.through._meta.db_table}
    privileges = {}
    for model in apps.get_models(include_auto_created=True):
        table = model._meta.db_table
        if table in append_only:
            privileges[table] = "SELECT, INSERT"
        elif table in removable:
            privileges[table] = "SELECT, INSERT, UPDATE, DELETE"
        else:
            privileges[table] = "SELECT, INSERT, UPDATE"
    privileges["django_migrations"] = "SELECT"
    return privileges


def revoke_statements(grants: list[str]) -> list[str]:
    """Turn SHOW GRANTS lines into REVOKEs for exactly what the user holds.

    REVOKE ALL is not used: it also names server-wide privileges such as SHUTDOWN, which hosted
    databases like TiDB Cloud do not give their administrators, so it is refused there.
    """
    statements = []
    for grant in grants:
        if grant.startswith("GRANT USAGE ON"):
            continue
        grant = grant.removesuffix(" WITH GRANT OPTION")
        privileges_and_target, user = grant.removeprefix("GRANT ").rsplit(" TO ", 1)
        statements.append(f"REVOKE {privileges_and_target} FROM {user}")
    return statements


def secure(app_user: str, password: str) -> None:
    database = connection.settings_dict["NAME"]
    quote = connection.ops.quote_name
    with connection.cursor() as cursor:
        cursor.execute("CREATE USER IF NOT EXISTS %s@'%%' IDENTIFIED BY %s", [app_user, password])
        cursor.execute("ALTER USER %s@'%%' IDENTIFIED BY %s", [app_user, password])
        cursor.execute("SHOW GRANTS FOR %s@'%%'", [app_user])
        for statement in revoke_statements([row[0] for row in cursor.fetchall()]):
            cursor.execute(statement)
        for table, allowed in table_privileges().items():
            cursor.execute(
                f"GRANT {allowed} ON {quote(database)}.{quote(table)} TO %s@'%%'", [app_user]
            )


def checks_are_enforced() -> bool:
    try:
        with transaction.atomic(), connection.cursor() as cursor:
            cursor.execute(
                "INSERT INTO assets_room (name, floor, faculty) VALUES ('check', 99, 'shared')"
            )
            transaction.set_rollback(True)
    except DatabaseError as error:
        return error.args[0] == CHECK_VIOLATED
    return False


def missing_checks() -> list[str]:
    """CHECK constraints the models declare but the database does not have."""
    missing = []
    with connection.cursor() as cursor:
        for model in apps.get_models():
            declared = [c.name for c in model._meta.constraints if isinstance(c, CheckConstraint)]
            if not declared:
                continue
            cursor.execute(f"SHOW CREATE TABLE {connection.ops.quote_name(model._meta.db_table)}")
            definition = cursor.fetchone()[1]
            missing += [name for name in declared if f"`{name}` CHECK" not in definition]
    return missing


class Command(BaseCommand):
    help = "Restrict the app's database user and make sure CHECK constraints are enforced."

    def add_arguments(self, parser):
        parser.add_argument("--app-user", required=True)

    def handle(self, *, app_user, **options):
        password = os.environ.get("APP_DB_PASSWORD")
        if not password:
            raise CommandError("Set APP_DB_PASSWORD for the app's database user.")
        if app_user == connection.settings_dict["USER"]:
            raise CommandError("--app-user must not be the administrator running this command.")
        if not checks_are_enforced():
            raise CommandError(
                "This database accepts rows that break CHECK constraints. On TiDB, they must be "
                "switched on before the tables are created: migrate into an empty database."
            )
        if missing := missing_checks():
            raise CommandError(f"The database is missing these rules: {', '.join(missing)}")
        secure(app_user, password)
        self.stdout.write(self.style.SUCCESS(f"{app_user} is restricted; checks are enforced."))
