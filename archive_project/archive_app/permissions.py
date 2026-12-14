"""
Role-based access control (RBAC) for the Digital Archive.

Permissions are plain string codes. A Role holds a list of codes; every user
has exactly one Role through their UserProfile. Django superusers are always
granted every permission.

Usage in views:
    @permission_required_code('document.upload')
    def upload_document(request): ...

Usage in templates (via the `can` context variable):
    {% if can.document_upload %} ... {% endif %}

Every module has View / Create / Edit / Delete rights (see MODULES) plus
optional special rights. A user's effective permissions are their role's
permissions plus any per-user additions, minus any per-user removals.
"""
from functools import wraps

from django.http import JsonResponse
from django.shortcuts import render

# ---------------------------------------------------------------------------
# Permission registry - one row per module, CRUD columns + special rights.
# This single structure drives the role editor, the per-user editor, the
# permission matrix, the sidebar and every server-side check.
# ---------------------------------------------------------------------------
ACTIONS = [
    ('view', 'View', 'fa-eye'),
    ('create', 'Create', 'fa-plus'),
    ('edit', 'Edit', 'fa-pen'),
    ('delete', 'Delete', 'fa-trash-can'),
]

MODULES = [
    {
        'key': 'dashboard', 'section': 'Workspace', 'label': 'Dashboard', 'icon': 'fa-gauge-high', 'url': '/dashboard/',
        'description': 'Home page with KPIs, storage and recent activity.',
        'actions': {'view': ('dashboard.view', 'Open the dashboard')},
    },
    {
        'key': 'document', 'section': 'Workspace', 'label': 'Documents', 'icon': 'fa-file-lines', 'url': '/documents/',
        'description': 'Archived records. Limited to the user\'s own department unless "All departments" is given.',
        'actions': {
            'view': ('document.view', 'View, search and preview documents'),
            'create': ('document.upload', 'Upload new documents'),
            'edit': ('document.edit', 'Edit document details and approve uploads'),
            'delete': ('document.delete', 'Delete documents'),
        },
        'extras': [
            ('document.download', 'Download', 'Download the original files'),
            ('document.view_all', 'All departments', 'See documents of every department, not only their own'),
            ('document.view_confidential', 'Confidential', 'Open documents marked confidential'),
        ],
    },
    {
        'key': 'folder', 'section': 'Workspace', 'label': 'Folders', 'icon': 'fa-folder-tree', 'url': '/folders/',
        'description': 'Folder structure inside each department.',
        'actions': {
            'view': ('folder.view', 'Browse folders'),
            'create': ('folder.create', 'Create folders'),
            'edit': ('folder.edit', 'Rename and edit folders'),
            'delete': ('folder.delete', 'Delete empty folders'),
        },
    },
    {
        'key': 'department', 'section': 'Master Data', 'label': 'Departments', 'icon': 'fa-building', 'url': '/parameter/?submenu=department',
        'description': 'Organisational units that own documents.',
        'actions': {
            'view': ('department.view', 'View the department list'),
            'create': ('department.create', 'Add departments'),
            'edit': ('department.edit', 'Edit departments'),
            'delete': ('department.delete', 'Delete unused departments'),
        },
    },
    {
        'key': 'category', 'section': 'Master Data', 'label': 'Categories', 'icon': 'fa-tags', 'url': '/parameter/?submenu=category',
        'description': 'Document classifications such as Loan, Credit or HR.',
        'actions': {
            'view': ('category.view', 'View categories'),
            'create': ('category.create', 'Add categories'),
            'edit': ('category.edit', 'Edit categories'),
            'delete': ('category.delete', 'Delete unused categories'),
        },
    },
    {
        'key': 'filetype', 'section': 'Master Data', 'label': 'File types', 'icon': 'fa-file-circle-check', 'url': '/parameter/?submenu=file_type',
        'description': 'File formats accepted for upload.',
        'actions': {
            'view': ('filetype.view', 'View file types'),
            'create': ('filetype.create', 'Add file types'),
            'edit': ('filetype.edit', 'Edit file types'),
            'delete': ('filetype.delete', 'Delete unused file types'),
        },
    },
    {
        'key': 'user', 'section': 'Administration', 'label': 'Users', 'icon': 'fa-users', 'url': '/users/',
        'description': 'User accounts and their lifecycle.',
        'actions': {
            'view': ('user.view', 'View the user directory and profiles'),
            'create': ('user.create', 'Create user accounts'),
            'edit': ('user.edit', 'Edit profiles, change role, reset passwords, reactivate'),
            'delete': ('user.delete', 'Deactivate accounts'),
        },
        'extras': [
            ('user.approve', 'Approve sign-ups', 'Approve or reject self-registered accounts'),
        ],
    },
    {
        'key': 'role', 'section': 'Administration', 'label': 'Roles & permissions', 'icon': 'fa-user-shield', 'url': '/roles/',
        'description': 'Who can see and do what. Highly sensitive.',
        'actions': {
            'view': ('role.view', 'View roles and the permission matrix'),
            'create': ('role.create', 'Create and clone roles'),
            'edit': ('role.edit', 'Change role and user permissions, enable/disable roles'),
            'delete': ('role.delete', 'Delete unused roles'),
        },
    },
    {
        'key': 'access', 'section': 'Administration', 'label': 'Department access', 'icon': 'fa-key', 'url': '/access/',
        'description': 'Access overview and temporary access to other departments.',
        'actions': {
            'view': ('access.view', 'View access overview and grants'),
            'create': ('access.grant', 'Grant access to another department'),
            'delete': ('access.revoke', 'Revoke department access'),
        },
        'extras': [
            ('access.review', 'Access review', 'Run and export the access review report'),
        ],
    },
    {
        'key': 'activity_log', 'section': 'Audit & Compliance', 'label': 'Activity log', 'icon': 'fa-clock-rotate-left', 'url': '/logs/activity/',
        'description': 'Audit trail of every change in the system.',
        'actions': {'view': ('log.activity.view', 'View the activity log')},
        'extras': [('log.activity.export', 'Export CSV', 'Export the activity log to CSV')],
    },
    {
        'key': 'login_log', 'section': 'Audit & Compliance', 'label': 'Login log', 'icon': 'fa-right-to-bracket', 'url': '/logs/login/',
        'description': 'Sign-in, sign-out and failed login attempts.',
        'actions': {'view': ('log.login.view', 'View the login log')},
        'extras': [('log.login.export', 'Export CSV', 'Export the login log to CSV')],
    },
]

MODULES_BY_KEY = {m['key']: m for m in MODULES}
SECTIONS = list(dict.fromkeys(m['section'] for m in MODULES))


def _module_codes(module):
    codes = [module['actions'][a][0] for a, _, _ in ACTIONS if a in module['actions']]
    return codes + [c for c, _, _ in module.get('extras', [])]


PERMISSION_GROUPS = [
    (section, [(code, label)
               for m in MODULES if m['section'] == section
               for code, label in ([(m['actions'][a][0], f"{m['label']}: {m['actions'][a][1]}")
                                    for a, _, _ in ACTIONS if a in m['actions']]
                                   + [(c, f"{m['label']}: {d}") for c, _, d in m.get('extras', [])])])
    for section in SECTIONS
]
ALL_PERMISSIONS = [code for _, perms in PERMISSION_GROUPS for code, _ in perms]
PERMISSION_LABELS = {code: label for _, perms in PERMISSION_GROUPS for code, label in perms}
# code -> the module's "view" code it depends on
VIEW_DEPENDENCY = {code: m['actions']['view'][0] for m in MODULES for code in _module_codes(m)
                   if code != m['actions']['view'][0]}

# Rights that warrant extra scrutiny in reviews and the UI.
PRIVILEGED_PERMISSIONS = {
    'role.create', 'role.edit', 'role.delete', 'user.create', 'user.edit', 'user.delete', 'user.approve',
    'document.delete', 'document.view_all', 'department.delete', 'category.delete', 'filetype.delete', 'access.grant',
}
ADMIN_PERMISSIONS = {'role.edit', 'user.create', 'user.edit'}


def normalize_permissions(codes):
    """Keep known codes only and add the 'view' right every other right depends on."""
    result = {c for c in codes if c in PERMISSION_LABELS}
    result |= {VIEW_DEPENDENCY[c] for c in result if c in VIEW_DEPENDENCY}
    return [c for c in ALL_PERMISSIONS if c in result]


def build_grid(checked, baseline=None, locked=False):
    """
    Structure for templates/archive_app/partials/perm_grid.html.
    `checked`  - codes that are on
    `baseline` - optional codes inherited from the role (per-user editor highlights differences)
    """
    checked = set(checked)
    base = set(baseline) if baseline is not None else None

    def cell(code, label, title):
        on = code in checked
        diff = ''
        if base is not None:
            if on and code not in base:
                diff = 'added'
            elif not on and code in base:
                diff = 'removed'
        return {'code': code, 'label': label, 'title': title, 'on': on, 'diff': diff,
                'base': (code in base) if base is not None else None,
                'privileged': code in PRIVILEGED_PERMISSIONS}

    sections = []
    for section in SECTIONS:
        rows = []
        for m in (m for m in MODULES if m['section'] == section):
            cells = []
            for action, action_label, _ in ACTIONS:
                if action in m['actions']:
                    code, desc = m['actions'][action]
                    cells.append({**cell(code, action_label, desc), 'action': action})
                else:
                    cells.append(None)
            extras = [{**cell(c, l, d), 'action': 'extra'} for c, l, d in m.get('extras', [])]
            all_cells = [c for c in cells if c] + extras
            rows.append({
                'key': m['key'], 'label': m['label'], 'icon': m['icon'], 'description': m['description'],
                'url': m['url'], 'cells': cells, 'extras': extras,
                'visible': cells[0]['on'],
                'on_count': sum(c['on'] for c in all_cells), 'total': len(all_cells),
                'custom': any(c['diff'] for c in all_cells),
            })
        sections.append({'name': section, 'modules': rows})
    return {'sections': sections, 'actions': ACTIONS, 'locked': locked,
            'on_count': len(checked & set(ALL_PERMISSIONS)), 'total': len(ALL_PERMISSIONS),
            'has_baseline': base is not None}


def visible_modules(codes):
    """Modules whose 'view' right is held: what appears in the user's sidebar."""
    codes = set(codes)
    return [m for m in MODULES if m['actions']['view'][0] in codes]


# ---------------------------------------------------------------------------
# Default system roles (seeded by migration, editable in the UI)
# ---------------------------------------------------------------------------
ROLE_SUPER_ADMIN = 'SUPER_ADMIN'
ROLE_ADMIN = 'ADMIN'
ROLE_MANAGER = 'MANAGER'
ROLE_OFFICER = 'OFFICER'
ROLE_AUDITOR = 'AUDITOR'
ROLE_VIEWER = 'VIEWER'

def _crud(*modules, actions=('view', 'create', 'edit', 'delete')):
    return [MODULES_BY_KEY[m]['actions'][a][0] for m in modules for a in actions if a in MODULES_BY_KEY[m]['actions']]


DEFAULT_ROLES = [
    {
        'code': ROLE_SUPER_ADMIN,
        'name': 'System Administrator',
        'description': 'Unrestricted access to every module, including role and permission management.',
        'permissions': list(ALL_PERMISSIONS),
        'level': 100,
    },
    {
        'code': ROLE_ADMIN,
        'name': 'Archive Administrator',
        'description': 'Manages the archive, users and master data across all departments.',
        'permissions': [p for p in ALL_PERMISSIONS if p not in ('role.create', 'role.edit', 'role.delete')],
        'level': 80,
    },
    {
        'code': ROLE_MANAGER,
        'name': 'Department Manager',
        'description': 'Full document and folder control within the assigned department.',
        'permissions': ['dashboard.view', *_crud('document', 'folder'), 'document.download',
                        'document.view_confidential', 'log.activity.view'],
        'level': 60,
    },
    {
        'code': ROLE_OFFICER,
        'name': 'Records Officer',
        'description': 'Uploads and retrieves documents within the assigned department.',
        'permissions': ['dashboard.view', 'document.view', 'document.upload', 'document.download', 'folder.view'],
        'level': 40,
    },
    {
        'code': ROLE_AUDITOR,
        'name': 'Compliance Auditor',
        'description': 'Read-only access to all records plus full audit trail visibility.',
        'permissions': ['dashboard.view', 'document.view', 'document.view_all', 'document.view_confidential',
                        'document.download', 'folder.view', 'user.view', 'role.view', 'access.view', 'access.review',
                        'log.activity.view', 'log.activity.export', 'log.login.view', 'log.login.export'],
        'level': 50,
    },
    {
        'code': ROLE_VIEWER,
        'name': 'Read-only User',
        'description': 'Views and downloads documents within the assigned department.',
        'permissions': ['dashboard.view', 'document.view', 'document.download', 'folder.view'],
        'level': 10,
    },
]

DEFAULT_SIGNUP_ROLE = ROLE_VIEWER


# ---------------------------------------------------------------------------
# Permission resolution
#   effective = role permissions + user's extra permissions - user's removed permissions
# ---------------------------------------------------------------------------
def role_permissions(role):
    return set(role.permissions or []) if role and role.is_active else set()


def resolve_permissions(user, role_perms=None):
    """Effective permission set. `role_perms` (set) may be passed to avoid re-reading the role."""
    if not user or not user.is_active:
        return set()
    if user.is_superuser:
        return set(ALL_PERMISSIONS)
    profile = getattr(user, 'profile', None)
    if profile is None:
        return set()
    return compose_permissions(role_perms if role_perms is not None else role_permissions(profile.role), profile)


def compose_permissions(role_perms, profile):
    """Role rights + the profile's added rights - its removed rights (ignores account status)."""
    perms = set(role_perms) | set(profile.extra_permissions or [])
    perms -= set(profile.revoked_permissions or [])
    # A right is only effective while the module's "view" right is held.
    return {c for c in perms if c in PERMISSION_LABELS and VIEW_DEPENDENCY.get(c, c) in perms}


def get_user_permissions(user):
    """Return the set of permission codes for a user (cached on the user object)."""
    if not user or not user.is_authenticated or not user.is_active:
        return frozenset()
    cached = getattr(user, '_archive_perms', None)
    if cached is not None:
        return cached
    perms = frozenset(resolve_permissions(user))
    user._archive_perms = perms
    return perms


def has_perm_code(user, code):
    return code in get_user_permissions(user)


def home_url(user):
    """First page the user is allowed to open (used after sign-in and for '/')."""
    perms = get_user_permissions(user)
    for m in MODULES:
        if m['actions']['view'][0] in perms:
            return m['url']
    return '/settings/'


def get_user_role(user):
    profile = getattr(user, 'profile', None)
    return getattr(profile, 'role', None) if profile else None


def get_user_department(user):
    profile = getattr(user, 'profile', None)
    return getattr(profile, 'department', None) if profile else None


class PermissionMap:
    """Template helper: {{ can.document_upload }} -> bool."""

    def __init__(self, user):
        self._perms = get_user_permissions(user)

    SHORTCUTS = {
        'any_master_data': ('department.view', 'category.view', 'filetype.view',
                            'folder.create', 'folder.edit', 'folder.delete'),
        'any_access': ('user.view', 'role.view', 'access.view', 'access.review'),
        'any_logs': ('log.activity.view', 'log.login.view'),
        'any_export': ('log.activity.export', 'log.login.export'),
    }

    def __getattr__(self, item):
        if item.startswith('_'):
            raise AttributeError(item)
        if item in self.SHORTCUTS:
            return any(c in self._perms for c in self.SHORTCUTS[item])
        return item.replace('_', '.', 1) in self._perms or item.replace('_', '.') in self._perms

    def __contains__(self, code):
        return code in self._perms


# ---------------------------------------------------------------------------
# Decorators
# ---------------------------------------------------------------------------
def _wants_json(request):
    return (
        request.headers.get('X-Requested-With') == 'XMLHttpRequest'
        or request.path.startswith('/api/')
        or 'application/json' in request.headers.get('Accept', '')
    )


def deny(request, code=None, message=None):
    """Build a 403 response and record the denial in the activity log."""
    from .audit import log_activity  # local import to avoid cycles

    message = message or 'You do not have permission to perform this action.'
    log_activity(
        request, 'ACCESS_DENIED', module='Security',
        description=f'Access denied to {request.path}' + (f' (requires {code})' if code else ''),
        status='FAILED',
    )
    if _wants_json(request):
        return JsonResponse({'status': 'error', 'message': message}, status=403)
    return render(request, 'archive_app/errors/403.html', {
        'message': message,
        'required_permission': PERMISSION_LABELS.get(code, code) if code else None,
    }, status=403)


def permission_required_code(*codes, require_all=True):
    """Require one (or all) permission codes. Implies login_required."""

    def decorator(view_func):
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            from django.contrib.auth.views import redirect_to_login

            if not request.user.is_authenticated:
                if _wants_json(request):
                    return JsonResponse({'status': 'error', 'message': 'Authentication required.'}, status=401)
                return redirect_to_login(request.get_full_path())
            perms = get_user_permissions(request.user)
            ok = all(c in perms for c in codes) if require_all else any(c in perms for c in codes)
            if not ok:
                return deny(request, codes[0] if len(codes) == 1 else ', '.join(codes))
            return view_func(request, *args, **kwargs)

        return _wrapped

    return decorator
