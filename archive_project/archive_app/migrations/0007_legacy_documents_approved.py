"""Documents uploaded before the status workflow existed were stored as DRAFT
by default although they were live archive records. Mark them APPROVED."""
from django.db import migrations


def forwards(apps, schema_editor):
    apps.get_model('archive_app', 'Document').objects.filter(status='DRAFT').update(status='APPROVED')


class Migration(migrations.Migration):

    dependencies = [
        ('archive_app', '0006_seed_roles_and_backfill'),
    ]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
