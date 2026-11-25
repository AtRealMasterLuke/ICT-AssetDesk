"""The starting categories. An ICT officer can change them in Settings."""

from django.db import migrations

CATEGORIES = [
    ("Personal device cannot get online", "incident"),
    ("Access point or switch fault", "incident"),
    ("Computer fault", "incident"),
    ("Printer or scanner fault", "incident"),
    ("Projector or AV fault", "incident"),
    ("System or portal fault", "incident"),
    ("Other fault", "incident"),
    ("Password reset", "request"),
    ("Operating system setup", "request"),
    ("How to use a system", "request"),
    ("Asset record is wrong", "request"),
    ("Other request", "request"),
    ("System or network change", "change"),
    ("Preventive maintenance", "maintenance"),
    ("Event AV support", "event"),
]


def add_categories(apps, schema_editor):
    Category = apps.get_model("tickets", "Category")
    for name, ticket_type in CATEGORIES:
        Category.objects.create(
            name=name, ticket_type=ticket_type, is_reset=name == "Password reset"
        )


class Migration(migrations.Migration):
    dependencies = [("tickets", "0001_initial")]
    operations = [migrations.RunPython(add_categories, migrations.RunPython.noop)]
