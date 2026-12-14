"""
Access Control module:
  * Overview      - posture KPIs, risk alerts, role distribution, recent access changes
  * Matrix        - every role x every permission on one editable screen
  * Grants        - time-bound access to additional departments
  * Access review - per-user effective access report (CSV) for periodic certification
  * Role lifecycle helpers - clone, enable/disable
"""
from collections import defaultdict
from datetime import datetime, time, timedelta

from django.contrib import messages
from django.contrib.auth.models import User
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from ..audit import log_activity
from ..models import AuditLog, Department, DepartmentAccess, Notification, Role
from ..permissions import (ACTIONS, ADMIN_PERMISSIONS, ALL_PERMISSIONS, MODULES, PERMISSION_LABELS,
                           PRIVILEGED_PERMISSIONS, compose_permissions, deny, get_user_permissions, has_perm_code,
                           normalize_permissions, permission_required_code)
from ..utils import paginate, parse_date
from .logs import _csv_response, _local

MODULE = 'Access Control'


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _effective(user, role_perms_by_id):
    if user.is_superuser:
        return set(ALL_PERMISSIONS)
    if not user.is_active:
        return set()
    profile = getattr(user, 'profile', None)
    if not profile:
        return set()
    return compose_permissions(role_perms_by_id.get(profile.role_id, set()), profile)


def _role_perm_map():
    return {r.id: set(r.permissions or []) if r.is_active else set() for r in Role.objects.all()}


def _locks_out_self(request, role, new_perms):
    """True if saving `new_perms` on `role` would remove the editor's own role-management access."""
    user = request.user
    if user.is_superuser:
        return False
    profile = getattr(user, 'profile', None)
    return bool(profile and profile.role_id == role.id and 'role.edit' not in new_perms)


def _user_rows(users, grants_by_user, role_perms):
    rows = []
    for u in users:
        profile = getattr(u, 'profile', None)
        perms = _effective(u, role_perms)
        grants = grants_by_user.get(u.id, [])
        global_scope = 'document.view_all' in perms
        depts = ([profile.department.name] if profile and profile.department_id else []) + [g.department.name for g in grants]
        rows.append({
            'user': u,
            'profile': profile,
            'role': profile.role if profile else None,
            'perm_count': len(perms),
            'privileged': bool(perms & PRIVILEGED_PERMISSIONS),
            'admin': bool(perms & ADMIN_PERMISSIONS),
            'global_scope': global_scope,
            'departments': depts,
            'grants': grants,
            'no_access': u.is_active and not global_scope and not depts and 'document.view' in perms,
            'status': 'Active' if u.is_active else ('Pending' if profile and not profile.approved_at else 'Deactivated'),
        })
    return rows


# ============================================
# OVERVIEW
# ============================================
@permission_required_code('access.view', 'role.view', require_all=False)
def access_overview(request):
    now = timezone.now()
    role_perms = _role_perm_map()
    users = list(User.objects.select_related('profile', 'profile__role', 'profile__department'))
    active_grants = DepartmentAccess.objects.active().select_related('user', 'department')
    grants_by_user = defaultdict(list)
    for g in active_grants:
        grants_by_user[g.user_id].append(g)
    rows = _user_rows(users, grants_by_user, role_perms)
    active_rows = [r for r in rows if r['user'].is_active]

    no_role = [r for r in active_rows if not r['user'].is_superuser and not r['role']]
    no_access = [r for r in active_rows if r['no_access']]
    admins = [r for r in active_rows if r['admin']]
    pending = [r for r in rows if r['status'] == 'Pending']
    expiring = [g for g in active_grants if g.expires_soon]
    roles = Role.objects.annotate(
        active_members=Count('members', filter=Q(members__user__is_active=True))).order_by('-level', 'name')
    disabled_with_members = [r for r in roles if not r.is_active and r.active_members]
    dormant_privileged = [r for r in admins if not r['user'].last_login or r['user'].last_login < now - timedelta(days=90)]

    alerts = []
    if no_role:
        alerts.append(('danger', 'fa-user-xmark', f'{len(no_role)} active account(s) have no role and therefore no access.',
                       '/access/review/?flag=no_role'))
    if no_access:
        alerts.append(('warning', 'fa-building-circle-xmark',
                       f'{len(no_access)} department-scoped user(s) have no department and see no records.',
                       '/access/review/?flag=no_access'))
    if pending:
        alerts.append(('warning', 'fa-user-clock', f'{len(pending)} account request(s) awaiting approval.', '/users/?status=pending'))
    if expiring:
        alerts.append(('info', 'fa-hourglass-half', f'{len(expiring)} department access grant(s) expire within 7 days.',
                       '/access/grants/?state=expiring'))
    if disabled_with_members:
        alerts.append(('warning', 'fa-ban', f'{len(disabled_with_members)} disabled role(s) still have members.', '/roles/'))
    if dormant_privileged:
        alerts.append(('warning', 'fa-user-secret',
                       f'{len(dormant_privileged)} administrator account(s) have not signed in for 90+ days.',
                       '/access/review/?flag=admin'))
    if len(admins) > max(3, len(active_rows) // 4):
        alerts.append(('info', 'fa-users-gear', f'{len(admins)} users hold administrative permissions. Review for least privilege.',
                       '/access/review/?flag=admin'))

    max_members = max([r.active_members for r in roles] or [0]) or 1
    context = {
        'page_title': 'Access Control',
        'nav': 'access_overview',
        'stats': {
            'users': len(active_rows),
            'admins': len(admins),
            'privileged': len([r for r in active_rows if r['privileged']]),
            'grants': len(active_grants),
            'roles': roles.count(),
        },
        'alerts': alerts,
        'roles': [(r, round(r.active_members * 100 / max_members)) for r in roles],
        'recent_changes': AuditLog.objects.filter(
            Q(module__in=['Roles', MODULE]) | Q(action__in=['PERMISSION_CHANGE', 'APPROVE', 'ACTIVATE', 'DEACTIVATE',
                                                           'PASSWORD_RESET'])
        ).select_related('user')[:10],
        'expiring': expiring[:5],
    }
    return render(request, 'archive_app/access/overview.html', context)


# ============================================
# PERMISSION MATRIX
# ============================================
@permission_required_code('role.view')
def permission_matrix(request):
    roles = list(Role.objects.annotate(members_count=Count('members')).order_by('-level', 'name'))
    can_edit = has_perm_code(request.user, 'role.edit')

    if request.method == 'POST':
        if not can_edit:
            return deny(request, 'role.edit')
        mine = set(get_user_permissions(request.user))
        changed = 0
        for role in roles:
            if role.code == 'SUPER_ADMIN':
                continue
            new_perms = normalize_permissions(request.POST.getlist(f'perm_{role.id}'))
            old = set(role.permissions or [])
            if set(new_perms) == old:
                continue
            if _locks_out_self(request, role, new_perms):
                messages.error(request, f'Not saved for "{role.name}": you would remove your own permission-editing rights.')
                continue
            beyond = set() if request.user.is_superuser else (set(new_perms) - old) - mine
            if beyond:
                messages.error(request, f'Not saved for "{role.name}": you can only give rights you hold yourself '
                                        f'({", ".join(PERMISSION_LABELS[p] for p in sorted(beyond))}).')
                continue
            role.permissions = new_perms
            role.save(update_fields=['permissions', 'updated_at'])
            changed += 1
            log_activity(request, 'PERMISSION_CHANGE', module='Roles', obj=role,
                         description=f'Updated permissions of role "{role.name}" via permission matrix',
                         changes={'added': [PERMISSION_LABELS[p] for p in sorted(set(new_perms) - old)],
                                  'removed': [PERMISSION_LABELS[p] for p in sorted(old - set(new_perms))]})
        if changed:
            messages.success(request, f'Permissions updated for {changed} role(s). Changes are effective immediately.')
        else:
            messages.info(request, 'No permission changes were made.')
        return redirect('/access/matrix/')

    perm_sets = {r.id: set(r.permissions or []) for r in roles}
    action_labels = {a: label for a, label, _ in ACTIONS}
    sections = []
    for m in MODULES:
        rows = [(m['actions'][a][0], action_labels[a], m['actions'][a][1]) for a, _, _ in ACTIONS if a in m['actions']]
        rows += [(c, l, d) for c, l, d in m.get('extras', [])]
        if not sections or sections[-1]['name'] != m['section']:
            sections.append({'name': m['section'], 'modules': []})
        sections[-1]['modules'].append({
            'module': m,
            'rows': [{'code': code, 'label': label, 'title': title, 'privileged': code in PRIVILEGED_PERMISSIONS,
                      'is_view': code == m['actions']['view'][0], 'view_code': m['actions']['view'][0],
                      'cells': [(r, code in perm_sets[r.id]) for r in roles]} for code, label, title in rows],
        })
    return render(request, 'archive_app/access/matrix.html', {
        'page_title': 'Permission Matrix',
        'nav': 'access_matrix',
        'roles': roles,
        'sections': sections,
        'can_edit': can_edit,
    })


# ============================================
# DEPARTMENT ACCESS GRANTS
# ============================================
@permission_required_code('access.view')
def grant_list(request):
    now = timezone.now()
    qs = DepartmentAccess.objects.select_related('user', 'department', 'granted_by', 'revoked_by')
    state = request.GET.get('state', 'active')
    if state == 'active':
        qs = qs.active()
    elif state == 'expiring':
        qs = qs.active().filter(expires_at__isnull=False, expires_at__lte=now + timedelta(days=7))
    elif state == 'expired':
        qs = qs.filter(revoked_at__isnull=True, expires_at__lte=now)
    elif state == 'revoked':
        qs = qs.filter(revoked_at__isnull=False)
    q = request.GET.get('q', '').strip()
    if q:
        qs = qs.filter(Q(user__username__icontains=q) | Q(user__first_name__icontains=q)
                       | Q(user__last_name__icontains=q) | Q(reason__icontains=q))
    if request.GET.get('department'):
        qs = qs.filter(department_id=request.GET['department'])

    return render(request, 'archive_app/access/grants.html', {
        'page_title': 'Department Access',
        'nav': 'access_grants',
        'page': paginate(request, qs, 25),
        'state': state,
        'q': q,
        'departments': Department.objects.filter(is_active=True),
        'users': User.objects.filter(is_active=True).select_related('profile__department').order_by('username'),
        'counts': {
            'active': DepartmentAccess.objects.active().count(),
            'expiring': DepartmentAccess.objects.active().filter(expires_at__isnull=False,
                                                                 expires_at__lte=now + timedelta(days=7)).count(),
        },
        'preselect_user': request.GET.get('user', ''),
        'min_date': (timezone.localdate() + timedelta(days=1)).isoformat(),
    })


@require_POST
@permission_required_code('access.grant')
def grant_create(request):
    back = request.POST.get('next') or '/access/grants/'
    user = User.objects.filter(id=request.POST.get('user') or 0, is_active=True).select_related('profile').first()
    department = Department.objects.filter(id=request.POST.get('department') or 0, is_active=True).first()
    reason = request.POST.get('reason', '').strip()
    expires_on = parse_date(request.POST.get('expires_on'))

    errors = []
    if user is None:
        errors.append('Select an active user.')
    if department is None:
        errors.append('Select a department.')
    if len(reason) < 5:
        errors.append('A business justification of at least 5 characters is required.')
    if expires_on and expires_on <= timezone.localdate():
        errors.append('Expiry date must be in the future.')
    if user and department:
        if getattr(user.profile, 'department_id', None) == department.id:
            errors.append(f'{department.name} is already {user.username}\'s home department.')
        elif DepartmentAccess.objects.active().filter(user=user, department=department).exists():
            errors.append(f'{user.username} already has active access to {department.name}.')
    if errors:
        for e in errors:
            messages.error(request, e)
        return redirect(back)

    expires_at = None
    if expires_on:
        expires_at = timezone.make_aware(datetime.combine(expires_on, time(23, 59, 59)))
    grant = DepartmentAccess.objects.create(user=user, department=department, reason=reason[:255],
                                            expires_at=expires_at, granted_by=request.user)
    until = f' until {expires_on:%d %b %Y}' if expires_on else ' (no expiry)'
    log_activity(request, 'PERMISSION_CHANGE', module=MODULE, obj=user,
                 description=f'Granted {user.username} access to {department.name}{until}',
                 changes={'department': department.name, 'expires': str(expires_on) if expires_on else None,
                          'reason': reason})
    Notification.objects.create(user=user, notification_type='INFO', link='/documents/',
                                message=f'You have been granted access to the {department.name} department{until}.')
    messages.success(request, f'Access to {department.name} granted to {user.username}{until}.')
    return redirect(back)


@require_POST
@permission_required_code('access.revoke')
def grant_revoke(request, grant_id):
    grant = get_object_or_404(DepartmentAccess.objects.select_related('user', 'department'), id=grant_id)
    if grant.state != 'ACTIVE':
        messages.info(request, 'This grant is no longer active.')
    else:
        grant.revoked_at, grant.revoked_by = timezone.now(), request.user
        grant.save(update_fields=['revoked_at', 'revoked_by'])
        log_activity(request, 'PERMISSION_CHANGE', module=MODULE, obj=grant.user,
                     description=f'Revoked {grant.user.username}\'s access to {grant.department.name}',
                     changes={'department': grant.department.name})
        Notification.objects.create(user=grant.user, notification_type='WARNING',
                                    message=f'Your access to the {grant.department.name} department has been revoked.')
        messages.success(request, f'Access to {grant.department.name} revoked for {grant.user.username}.')
    return redirect(request.POST.get('next') or '/access/grants/')


# ============================================
# ACCESS REVIEW (certification report)
# ============================================
@permission_required_code('access.review')
def access_review(request):
    users = User.objects.select_related('profile', 'profile__role', 'profile__department').order_by('username')
    q = request.GET.get('q', '').strip()
    if q:
        users = users.filter(Q(username__icontains=q) | Q(first_name__icontains=q) | Q(last_name__icontains=q)
                             | Q(email__icontains=q))
    if request.GET.get('role'):
        users = users.filter(profile__role_id=request.GET['role'])
    if request.GET.get('status') == 'active':
        users = users.filter(is_active=True)
    elif request.GET.get('status') == 'inactive':
        users = users.filter(is_active=False)

    grants_by_user = defaultdict(list)
    for g in DepartmentAccess.objects.active().select_related('department'):
        grants_by_user[g.user_id].append(g)
    rows = _user_rows(users, grants_by_user, _role_perm_map())

    flag = request.GET.get('flag', '')
    if flag == 'admin':
        rows = [r for r in rows if r['admin']]
    elif flag == 'privileged':
        rows = [r for r in rows if r['privileged']]
    elif flag == 'no_role':
        rows = [r for r in rows if r['user'].is_active and not r['user'].is_superuser and not r['role']]
    elif flag == 'no_access':
        rows = [r for r in rows if r['no_access']]
    elif flag == 'grants':
        rows = [r for r in rows if r['grants']]

    if request.GET.get('export') == 'csv':
        log_activity(request, 'EXPORT', module=MODULE, description=f'Exported access review report ({len(rows)} users)')
        role_perms = _role_perm_map()
        data = (
            [r['user'].username, r['user'].get_full_name(), r['user'].email, r['status'],
             'Superuser' if r['user'].is_superuser else (r['role'].name if r['role'] else 'None'),
             'All departments' if r['global_scope'] else '; '.join(r['departments']) or 'None',
             '; '.join(f"{g.department.name} (until {g.expires_at:%Y-%m-%d})" if g.expires_at else g.department.name
                       for g in r['grants']),
             'Yes' if r['admin'] else 'No', 'Yes' if r['privileged'] else 'No',
             '; '.join(sorted(_effective(r['user'], role_perms))),
             _local(r['user'].last_login), _local(r['user'].date_joined)]
            for r in rows
        )
        return _csv_response(f'access-review-{timezone.localdate():%Y%m%d}.csv',
                             ['Username', 'Full name', 'Email', 'Status', 'Role', 'Data scope', 'Additional grants',
                              'Administrator', 'Privileged', 'Effective permissions', 'Last sign-in', 'Created'], data)

    return render(request, 'archive_app/access/review.html', {
        'page_title': 'Access Review',
        'nav': 'access_review',
        'rows': rows,
        'roles': Role.objects.order_by('-level', 'name'),
        'flag': flag,
        'q': q,
        'generated_at': timezone.now(),
        'perm_total': len(ALL_PERMISSIONS),
        'filters_active': any(request.GET.get(k) for k in ('q', 'role', 'status', 'flag')),
    })


# ============================================
# ROLE LIFECYCLE
# ============================================
@require_POST
@permission_required_code('role.create')
def role_clone(request, role_id):
    source = get_object_or_404(Role, id=role_id)
    base_name = f'{source.name} (copy)'
    name, n = base_name, 1
    while Role.objects.filter(name__iexact=name).exists():
        n += 1
        name = f'{source.name} (copy {n})'
    code_base = f'{source.code}_COPY'[:34]
    code, n = code_base, 1
    while Role.objects.filter(code=code).exists():
        n += 1
        code = f'{code_base}_{n}'
    perms = list(source.permissions)
    if source.code == 'SUPER_ADMIN':
        perms = [p for p in perms if not p.startswith('role.') or p == 'role.view']
    if not request.user.is_superuser:
        perms = [p for p in perms if p in get_user_permissions(request.user)]  # never clone rights you lack
    clone = Role.objects.create(name=name, code=code, description=source.description, permissions=perms,
                                level=min(source.level, 99), is_system=False)
    log_activity(request, 'CREATE', module='Roles', obj=clone, description=f'Cloned role "{source.name}" as "{clone.name}"')
    messages.success(request, f'Role "{clone.name}" created from "{source.name}". Rename it and adjust its permissions.')
    return redirect(f'/roles/?role={clone.id}')


@require_POST
@permission_required_code('role.edit')
def role_toggle(request, role_id):
    role = get_object_or_404(Role, id=role_id)
    if role.code == 'SUPER_ADMIN':
        messages.error(request, 'The System Administrator role cannot be disabled.')
    elif role.is_active and _locks_out_self(request, role, []):
        messages.error(request, 'You cannot disable the role you are using to manage roles.')
    else:
        role.is_active = not role.is_active
        role.save(update_fields=['is_active', 'updated_at'])
        state = 'Enabled' if role.is_active else 'Disabled'
        log_activity(request, 'ACTIVATE' if role.is_active else 'DEACTIVATE', module='Roles', obj=role,
                     description=f'{state} role "{role.name}" ({role.members.count()} member(s) affected)')
        messages.success(request, f'Role "{role.name}" {state.lower()}.'
                         + ('' if role.is_active else ' Its members now have no permissions until the role is re-enabled.'))
    return redirect(f'/roles/?role={role.id}')
