from django.apps import AppConfig
from django.db.models.signals import pre_migrate


def enforce_checks_on_tidb(using, **kwargs):
    """TiDB ignores CHECK constraints unless told otherwise, and only honours them if they
    are switched on before the tables are created."""
    from django.db import connections

    connection = connections[using]
    if connection.is_tidb:
        with connection.cursor() as cursor:
            cursor.execute("SET GLOBAL tidb_enable_check_constraint = ON")


class CoreConfig(AppConfig):
    name = "core"

    def ready(self):
        pre_migrate.connect(enforce_checks_on_tidb, sender=self)
