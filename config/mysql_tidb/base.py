from django.db.backends.mysql import base, features, schema


class DatabaseFeatures(features.DatabaseFeatures):
    # TiDB calls itself MySQL 8.0.11, so Django assumes it has no CHECK constraints and
    # silently leaves them out. MySQL 8.4 and TiDB 8.5 both have them.
    supports_column_check_constraints = True
    supports_table_check_constraints = True


class DatabaseSchemaEditor(schema.DatabaseSchemaEditor):
    # TiDB cannot add a column and its foreign key in one statement, so use two.
    sql_create_column_inline_fk = None
    # TiDB compares text case-sensitively by default, which would break searching and let
    # "sn1" and "SN1" be two serial numbers. Use MySQL's default on both.
    sql_create_table = (
        "CREATE TABLE %(table)s (%(definition)s) CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci"
    )


class DatabaseWrapper(base.DatabaseWrapper):
    SchemaEditorClass = DatabaseSchemaEditor
    features_class = DatabaseFeatures

    @property
    def is_tidb(self) -> bool:
        return "tidb" in self.mysql_server_data["version"].lower()
