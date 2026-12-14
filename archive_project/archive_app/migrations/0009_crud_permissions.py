"""
Module-level CRUD permissions.

Converts the old coarse permission codes into the module x (view/create/edit/delete)
model and adds per-user permission overrides. Existing users keep exactly the
access they had before:

    folder.manage     -> folder.view/create/edit/delete
    parameter.manage  -> department.*, category.*, filetype.*
    user.manage       -> user.create/edit/delete/approve, access.grant/revoke
    role.manage       -> role.view/create/edit/delete, access.view
    user.view         -> access.view, access.review
    log.export        -> log.activity.export / log.login.export
    (everyone)        -> dashboard.view; document.view -> folder.view
"""
from django.db import migrations, models

CRUD = ('view', 'create', 'edit', 'delete')

LEGACY = {
    'folder.manage': [f'folder.{a}' for a in CRUD],
    'parameter.manage': [f'{m}.{a}' for m in ('department', 'category', 'filetype') for a in CRUD],
    'user.manage': ['user.view', 'user.create', 'user.edit', 'user.delete', 'user.approve',
                    'access.view', 'access.grant', 'access.revoke'],
    'role.manage': [f'role.{a}' for a in CRUD] + ['access.view'],
    'user.view': ['user.view', 'access.view', 'access.review'],
}


def convert(codes):
    codes = set(codes or [])
    out = {c for c in codes if c not in LEGACY and c != 'log.export'}
    for old, new in LEGACY.items():
        if old in codes:
            out.update(new)
    if 'log.export' in codes:
        if 'log.activity.view' in codes:
            out.add('log.activity.export')
        if 'log.login.view' in codes:
            out.add('log.login.export')
    out.add('dashboard.view')
    if 'document.view' in codes:
        out.add('folder.view')
    return sorted(out)


def forwards(apps, schema_editor):
    Role = apps.get_model('archive_app', 'Role')
    for role in Role.objects.all():
        role.permissions = convert(role.permissions)
        role.save(update_fields=['permissions'])


class Migration(migrations.Migration):

    dependencies = [
        ('archive_app', '0008_department_access_grants'),
    ]

    operations = [
        migrations.AddField(
            model_name='userprofile',
            name='extra_permissions',
            field=models.JSONField(blank=True, default=list),
        ),
        migrations.AddField(
            model_name='userprofile',
            name='revoked_permissions',
            field=models.JSONField(blank=True, default=list),
        ),
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
