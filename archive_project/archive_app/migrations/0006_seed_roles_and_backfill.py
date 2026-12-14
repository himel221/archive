"""
Seed the default RBAC roles and bring existing data up to date:

* Superusers / staff  -> System Administrator
* Other existing users -> Archive Administrator (they previously had unrestricted
  access, so this preserves their capabilities; downgrade them from
  User Management as appropriate).
* Existing accounts are marked as approved.
* Activity log rows get a username snapshot.
* Documents get a byte size (used for storage statistics).
"""
import os

from django.db import migrations

# Frozen copy of permissions.DEFAULT_ROLES at the time of this migration.
ALL = [
    'document.view', 'document.view_all', 'document.view_confidential', 'document.download',
    'document.upload', 'document.edit', 'document.delete', 'folder.manage', 'parameter.manage',
    'user.view', 'user.manage', 'role.manage', 'log.activity.view', 'log.login.view', 'log.export',
]
ROLES = [
    ('SUPER_ADMIN', 'System Administrator', 100,
     'Unrestricted access to every module, including role and permission management.', ALL),
    ('ADMIN', 'Archive Administrator', 80,
     'Manages the archive, users and master data across all departments.',
     [p for p in ALL if p != 'role.manage']),
    ('MANAGER', 'Department Manager', 60, 'Full document control within the assigned department.',
     ['document.view', 'document.view_confidential', 'document.download', 'document.upload', 'document.edit',
      'document.delete', 'folder.manage', 'log.activity.view']),
    ('AUDITOR', 'Compliance Auditor', 50, 'Read-only access to all records plus full audit trail visibility.',
     ['document.view', 'document.view_all', 'document.view_confidential', 'document.download', 'user.view',
      'log.activity.view', 'log.login.view', 'log.export']),
    ('OFFICER', 'Records Officer', 40, 'Uploads and retrieves documents within the assigned department.',
     ['document.view', 'document.download', 'document.upload']),
    ('VIEWER', 'Read-only User', 10, 'Views and downloads documents within the assigned department.',
     ['document.view', 'document.download']),
]


def forwards(apps, schema_editor):
    Role = apps.get_model('archive_app', 'Role')
    User = apps.get_model('auth', 'User')
    UserProfile = apps.get_model('archive_app', 'UserProfile')
    AuditLog = apps.get_model('archive_app', 'AuditLog')
    Document = apps.get_model('archive_app', 'Document')

    roles = {}
    for code, name, level, desc, perms in ROLES:
        roles[code], _ = Role.objects.update_or_create(
            code=code,
            defaults={'name': name, 'level': level, 'description': desc, 'permissions': perms,
                      'is_system': True, 'is_active': True},
        )

    for user in User.objects.all():
        profile, _ = UserProfile.objects.get_or_create(user=user)
        if profile.role_id is None:
            profile.role = roles['SUPER_ADMIN'] if (user.is_superuser or user.is_staff) else roles['ADMIN']
        if profile.approved_at is None:
            profile.approved_at = user.date_joined
        profile.save()

    for log in AuditLog.objects.filter(username='').exclude(user=None).select_related('user'):
        log.username = log.user.username
        log.module = log.module or {'Document': 'Documents', 'Folder': 'Folders', 'User': 'Users'}.get(log.model_name, '')
        log.save(update_fields=['username', 'module'])

    for doc in Document.objects.filter(size_bytes=0).exclude(file=''):
        try:
            path = doc.file.path
            if os.path.exists(path):
                doc.size_bytes = os.path.getsize(path)
                doc.save(update_fields=['size_bytes'])
        except Exception:
            pass


def backwards(apps, schema_editor):
    apps.get_model('archive_app', 'UserProfile').objects.update(role=None)
    apps.get_model('archive_app', 'Role').objects.filter(is_system=True).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('archive_app', '0005_rbac_activity_login_logs'),
    ]

    operations = [
        migrations.RunPython(forwards, backwards),
    ]
