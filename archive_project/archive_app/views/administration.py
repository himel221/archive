"""User directory, account lifecycle and role/permission management."""
import secrets
import string
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.contrib.sessions.models import Session
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_POST

from ..audit import diff_fields, log_activity, log_login
from ..models import AuditLog, Department, DepartmentAccess, LoginLog, Notification, Role, get_user_profile
from ..permissions import (ALL_PERMISSIONS, PERMISSION_LABELS, build_grid, deny, get_user_permissions,
                           compose_permissions, has_perm_code, normalize_permissions, permission_required_code,
                           role_permissions, visible_modules)
from ..utils import paginate


def _generate_password(length=14):
    alphabet = string.ascii_letters + string.digits
    while True:
        pwd = ''.join(secrets.choice(alphabet) for _ in range(length - 2)) + secrets.choice('!@#$%&*') + secrets.choice(string.digits)
        if any(c.islower() for c in pwd) and any(c.isupper() for c in pwd):
            return pwd


def _end_user_sessions(user):
    """Invalidate every active session belonging to `user`."""
    ended = 0
    for session in Session.objects.filter(expire_date__gte=timezone.now()):
        if session.get_decoded().get('_auth_user_id') == str(user.pk):
            session.delete()
            ended += 1
    return ended


def _guard_target(request, target):
    """Only superusers may modify superusers; nobody may lock themselves out."""
    if target.is_superuser and not request.user.is_superuser:
        return deny(request, 'user.edit', 'Only a superuser can modify a superuser account.')
    return None


def _beyond_own_rights(request, codes):
    """Codes the editor is trying to hand out that they do not hold themselves (no privilege escalation)."""
    if request.user.is_superuser:
        return set()
    return set(codes) - set(get_user_permissions(request.user))


def _labels(codes):
    return [PERMISSION_LABELS.get(c, c) for c in sorted(codes)]


# ============================================
# USER DIRECTORY
# ============================================
@permission_required_code('user.view')
def user_list(request):
    users = User.objects.select_related('profile', 'profile__role', 'profile__department').order_by('-date_joined')
    q = request.GET.get('q', '').strip()
    if q:
        users = users.filter(Q(username__icontains=q) | Q(first_name__icontains=q) | Q(last_name__icontains=q)
                             | Q(email__icontains=q) | Q(profile__employee_id__icontains=q))
    if request.GET.get('role'):
        users = users.filter(profile__role_id=request.GET['role'])
    if request.GET.get('department'):
        users = users.filter(profile__department_id=request.GET['department'])
    status = request.GET.get('status', '')
    if status == 'active':
        users = users.filter(is_active=True)
    elif status == 'inactive':
        users = users.filter(is_active=False, profile__approved_at__isnull=False)
    elif status == 'pending':
        users = users.filter(is_active=False, profile__approved_at__isnull=True)

    context = {
        'page_title': 'User Management',
        'nav': 'users',
        'page': paginate(request, users, 20),
        'roles': Role.objects.filter(is_active=True),
        'departments': Department.objects.filter(is_active=True),
        'stats': {
            'total': User.objects.count(),
            'active': User.objects.filter(is_active=True).count(),
            'pending': User.objects.filter(is_active=False, profile__approved_at__isnull=True).count(),
            'inactive': User.objects.filter(is_active=False, profile__approved_at__isnull=False).count(),
        },
        'status': status,
        'q': q,
    }
    return render(request, 'archive_app/users/user_list.html', context)


@sensitive_post_parameters('password')
@permission_required_code('user.create')
def user_create(request):
    form = {}
    if request.method == 'POST':
        form = {k: request.POST.get(k, '').strip() for k in
                ('username', 'email', 'first_name', 'last_name', 'employee_id', 'designation', 'phone',
                 'role', 'department')}
        errors = []
        if len(form['username']) < 3:
            errors.append('Username must be at least 3 characters.')
        elif User.objects.filter(username__iexact=form['username']).exists():
            errors.append('That username is already taken.')
        try:
            validate_email(form['email'])
            if User.objects.filter(email__iexact=form['email']).exists():
                errors.append('That email address is already registered.')
        except ValidationError:
            errors.append('Please enter a valid email address.')
        if not form['first_name']:
            errors.append('First name is required.')
        role = Role.objects.filter(id=form['role'] or 0, is_active=True).first()
        if role is None:
            errors.append('Please select a role.')
        elif role.code == 'SUPER_ADMIN' and not request.user.is_superuser and not has_perm_code(request.user, 'role.edit'):
            errors.append('You are not allowed to grant the System Administrator role.')
        department = Department.objects.filter(id=form['department'] or 0).first()

        password = request.POST.get('password', '') or _generate_password()
        generated = not request.POST.get('password')
        if not generated:
            try:
                validate_password(password)
            except ValidationError as exc:
                errors.extend(exc.messages)

        if not errors:
            user = User.objects.create_user(
                username=form['username'], email=form['email'], password=password,
                first_name=form['first_name'], last_name=form['last_name'], is_active=True,
            )
            profile = user.profile
            profile.role = role
            profile.department = department
            profile.employee_id = form['employee_id'] or None
            profile.designation = form['designation'] or None
            profile.phone = form['phone'] or None
            profile.must_change_password = True
            profile.approved_by = request.user
            profile.approved_at = timezone.now()
            profile.save()
            log_activity(request, 'CREATE', module='Users', obj=user,
                         description=f'Created user {user.username} with role {role.name}',
                         changes={'role': role.name, 'department': str(department) if department else None})
            messages.success(request, f'User "{user.username}" created. They must change their password at first sign-in.')
            if generated:
                messages.warning(request, f'Temporary password for {user.username}: {password} — share it securely; '
                                          f'it will not be shown again.')
            return redirect(f'/users/{user.id}/')
        for e in errors:
            messages.error(request, e)

    return render(request, 'archive_app/users/user_form.html', {
        'page_title': 'New User', 'nav': 'users', 'form': form, 'is_new': True,
        'roles': Role.objects.filter(is_active=True), 'departments': Department.objects.filter(is_active=True),
    })


@permission_required_code('user.view')
def user_detail(request, user_id):
    target = get_object_or_404(User.objects.select_related('profile', 'profile__role', 'profile__department'), id=user_id)
    profile = get_user_profile(target)
    can_manage = has_perm_code(request.user, 'user.edit')

    if request.method == 'POST':
        if not can_manage:
            return deny(request, 'user.edit')
        guard = _guard_target(request, target)
        if guard:
            return guard
        user_vals = {
            'first_name': request.POST.get('first_name', '').strip()[:150],
            'last_name': request.POST.get('last_name', '').strip()[:150],
            'email': request.POST.get('email', '').strip(),
        }
        role = Role.objects.filter(id=request.POST.get('role') or 0, is_active=True).first()
        department = Department.objects.filter(id=request.POST.get('department') or 0).first()
        profile_vals = {
            'role': role, 'department': department,
            'employee_id': request.POST.get('employee_id', '').strip() or None,
            'designation': request.POST.get('designation', '').strip() or None,
            'phone': request.POST.get('phone', '').strip() or None,
        }
        errors = []
        try:
            validate_email(user_vals['email'])
            if User.objects.filter(email__iexact=user_vals['email']).exclude(pk=target.pk).exists():
                errors.append('That email address is used by another account.')
        except ValidationError:
            errors.append('Please enter a valid email address.')
        if not user_vals['first_name']:
            errors.append('First name is required.')
        if role is None:
            errors.append('Please select a role.')
        elif role.code == 'SUPER_ADMIN' and not has_perm_code(request.user, 'role.edit'):
            errors.append('You are not allowed to grant the System Administrator role.')
        if target == request.user and role and role.id != profile.role_id and not target.is_superuser:
            errors.append('You cannot change your own role. Ask another administrator.')

        if errors:
            for e in errors:
                messages.error(request, e)
        else:
            changes = {**diff_fields(target, user_vals), **diff_fields(profile, profile_vals)}
            for k, v in user_vals.items():
                setattr(target, k, v)
            target.save()
            for k, v in profile_vals.items():
                setattr(profile, k, v)
            profile.save()
            if changes:
                action = 'PERMISSION_CHANGE' if ('role' in changes or 'department' in changes) else 'UPDATE'
                log_activity(request, action, module='Users', obj=target,
                             description=f'Updated user {target.username}', changes=changes)
                if 'role' in changes or 'department' in changes:
                    Notification.objects.create(
                        user=target, notification_type='INFO',
                        message=f'Your access was updated by {request.user.get_username()}: role '
                                f'"{role.name}", department "{department or "Not assigned"}".')
                messages.success(request, 'User details saved.')
            else:
                messages.info(request, 'No changes were made.')
            return redirect(f'/users/{target.id}/')

    perms = get_user_permissions(target) if target.is_active else frozenset()
    context = {
        'page_title': target.get_full_name() or target.username,
        'nav': 'users',
        'target': target,
        'profile': profile,
        'can_manage': can_manage,
        'roles': Role.objects.filter(is_active=True),
        'departments': Department.objects.filter(is_active=True),
        'perm_grid': build_grid(perms, baseline=role_permissions(profile.role) if target.is_active and not target.is_superuser else None),
        'visible': visible_modules(perms),
        'custom_count': len(set(profile.extra_permissions or []) - role_permissions(profile.role))
                        + len(set(profile.revoked_permissions or []) & role_permissions(profile.role)),
        'login_history': LoginLog.objects.filter(Q(user=target) | Q(username__iexact=target.username))[:20],
        'activity': AuditLog.objects.filter(user=target)[:20],
        'is_self': target == request.user,
        'effective_codes': perms,
        'grants': DepartmentAccess.objects.filter(user=target).select_related('department', 'granted_by')[:20],
        'grant_departments': Department.objects.filter(is_active=True).exclude(id=profile.department_id or 0),
        'min_date': (timezone.localdate() + timedelta(days=1)).isoformat(),
    }
    return render(request, 'archive_app/users/user_detail.html', context)


STATUS_ACTION_PERMISSION = {
    'approve': 'user.approve', 'reject': 'user.approve',
    'activate': 'user.edit', 'force_logout': 'user.edit',
    'deactivate': 'user.delete',
}


@require_POST
@permission_required_code('user.view')
def user_set_status(request, user_id):
    target = get_object_or_404(User, id=user_id)
    action = request.POST.get('action')
    needed = STATUS_ACTION_PERMISSION.get(action)
    if needed and not has_perm_code(request.user, needed):
        return deny(request, needed)
    guard = _guard_target(request, target)
    if guard:
        return guard
    profile = get_user_profile(target)

    if target == request.user and action in ('deactivate', 'reject'):
        messages.error(request, 'You cannot deactivate your own account.')
        return redirect(f'/users/{target.id}/')

    if action in ('approve', 'activate'):
        target.is_active = True
        target.save(update_fields=['is_active'])
        if profile.approved_at is None:
            profile.approved_at, profile.approved_by = timezone.now(), request.user
            profile.save(update_fields=['approved_at', 'approved_by'])
        log_activity(request, 'APPROVE' if action == 'approve' else 'ACTIVATE', module='Users', obj=target,
                     description=f'{"Approved" if action == "approve" else "Activated"} account {target.username}')
        Notification.objects.create(user=target, notification_type='SUCCESS',
                                    message='Your account has been approved. Welcome to the archive.')
        messages.success(request, f'Account "{target.username}" is now active.')
    elif action == 'deactivate':
        target.is_active = False
        target.save(update_fields=['is_active'])
        ended = _end_user_sessions(target)
        if ended:
            log_login(request, 'FORCED_LOGOUT', target.username, user=target, reason='Account deactivated by administrator')
        log_activity(request, 'DEACTIVATE', module='Users', obj=target,
                     description=f'Deactivated account {target.username} ({ended} session(s) ended)')
        messages.success(request, f'Account "{target.username}" deactivated and signed out everywhere.')
    elif action == 'reject':
        if profile.approved_at is not None:
            messages.error(request, 'Only pending requests can be rejected.')
        else:
            username = target.username
            log_activity(request, 'REJECT', module='Users', obj=target, description=f'Rejected account request {username}')
            target.delete()
            messages.success(request, f'Account request "{username}" rejected and removed.')
            return redirect('/users/?status=pending')
    elif action == 'force_logout':
        ended = _end_user_sessions(target)
        log_login(request, 'FORCED_LOGOUT', target.username, user=target,
                  reason=f'Signed out by {request.user.get_username()}')
        log_activity(request, 'UPDATE', module='Users', obj=target,
                     description=f'Forced sign-out of {target.username} ({ended} session(s))')
        messages.success(request, f'{ended} active session(s) ended for "{target.username}".')
    else:
        messages.error(request, 'Unknown action.')
    return redirect(request.POST.get('next') or f'/users/{target.id}/')


@require_POST
@permission_required_code('user.edit')
def user_reset_password(request, user_id):
    target = get_object_or_404(User, id=user_id)
    guard = _guard_target(request, target)
    if guard:
        return guard
    password = _generate_password()
    target.set_password(password)
    target.save()
    profile = get_user_profile(target)
    profile.must_change_password = True
    profile.save(update_fields=['must_change_password'])
    _end_user_sessions(target)
    log_activity(request, 'PASSWORD_RESET', module='Users', obj=target,
                 description=f'Reset password for {target.username}; user must change it at next sign-in')
    messages.success(request, f'Password reset for "{target.username}". All their sessions were ended.')
    messages.warning(request, f'Temporary password: {password} — share it securely; it will not be shown again.')
    return redirect(f'/users/{target.id}/')


# ============================================
# PER-USER PERMISSIONS (exceptions to the role)
# ============================================
@permission_required_code('user.view')
def user_permissions(request, user_id):
    target = get_object_or_404(User.objects.select_related('profile', 'profile__role'), id=user_id)
    profile = get_user_profile(target)
    can_edit = has_perm_code(request.user, 'role.edit') and not target.is_superuser and target != request.user
    role_perms = role_permissions(profile.role)

    if request.method == 'POST':
        if not has_perm_code(request.user, 'role.edit'):
            return deny(request, 'role.edit')
        guard = _guard_target(request, target)
        if guard:
            return guard
        if target == request.user and not request.user.is_superuser:
            messages.error(request, 'You cannot change your own permissions. Ask another administrator.')
            return redirect(f'/users/{target.id}/permissions/')
        old = compose_permissions(role_perms, profile)

        if request.POST.get('reset'):
            wanted = set(role_perms)
        else:
            wanted = set(normalize_permissions(request.POST.getlist('permissions')))
        escalation = _beyond_own_rights(request, wanted - old)
        if escalation:
            messages.error(request, 'You can only give rights that you hold yourself. Not allowed: '
                           + ', '.join(_labels(escalation)) + '.')
            return redirect(f'/users/{target.id}/permissions/')

        profile.extra_permissions = sorted(wanted - role_perms)
        profile.revoked_permissions = sorted(role_perms - wanted)
        profile.save(update_fields=['extra_permissions', 'revoked_permissions', 'updated_at'])
        added, removed = wanted - old, old - wanted
        if added or removed:
            log_activity(request, 'PERMISSION_CHANGE', module='Users', obj=target,
                         description=f'Changed individual permissions of {target.username}'
                                     + (' (reset to role defaults)' if request.POST.get('reset') else ''),
                         changes={'added': _labels(added), 'removed': _labels(removed)})
            Notification.objects.create(user=target, notification_type='INFO',
                                        message=f'Your permissions were updated by {request.user.get_username()}.')
            messages.success(request, f'Permissions for {target.username} saved. They apply immediately.')
        else:
            messages.info(request, 'No changes were made.')
        return redirect(f'/users/{target.id}/permissions/')

    effective = set(ALL_PERMISSIONS) if target.is_superuser else compose_permissions(role_perms, profile)
    return render(request, 'archive_app/users/user_permissions.html', {
        'page_title': f'Permissions · {target.get_full_name() or target.username}',
        'nav': 'users',
        'target': target,
        'profile': profile,
        'grid': build_grid(effective, baseline=None if target.is_superuser else role_perms, locked=not can_edit),
        'can_edit': can_edit,
        'is_self': target == request.user,
        'visible': visible_modules(effective),
        'added': _labels(set(profile.extra_permissions or []) - role_perms),
        'removed': _labels(set(profile.revoked_permissions or []) & role_perms),
    })


# ============================================
# ROLES & PERMISSIONS
# ============================================
def _role_code(name):
    base = ''.join(c for c in name.upper().replace(' ', '_') if c.isalnum() or c == '_')[:30] or 'ROLE'
    code, n = base, 1
    while Role.objects.filter(code=code).exists():
        n += 1
        code = f'{base}_{n}'
    return code


@permission_required_code('role.view')
def role_list(request):
    roles = Role.objects.annotate(members_count=Count('members')).order_by('-level', 'name')
    selected = None
    if request.GET.get('role'):
        selected = roles.filter(id=request.GET['role']).first()
    selected = selected or roles.first()
    can_edit = has_perm_code(request.user, 'role.edit')
    perms = set(selected.permissions or []) if selected else set()
    return render(request, 'archive_app/roles/role_list.html', {
        'page_title': 'Roles & Permissions',
        'nav': 'roles',
        'roles': roles,
        'selected': selected,
        'grid': build_grid(perms, locked=not can_edit or (selected and selected.code == 'SUPER_ADMIN')) if selected else None,
        'visible': visible_modules(perms),
        'members': selected.members.select_related('user').order_by('user__username')[:8] if selected else [],
        'can_edit': can_edit,
    })


@require_POST
@permission_required_code('role.view')
def role_save(request, role_id=None):
    needed = 'role.edit' if role_id else 'role.create'
    if not has_perm_code(request.user, needed):
        return deny(request, needed)
    role = get_object_or_404(Role, id=role_id) if role_id else Role()
    back = '/roles/' + (f'?role={role.id}' if role.id else '')
    name = request.POST.get('name', '').strip()
    if not name:
        messages.error(request, 'Role name is required.')
        return redirect(back)
    if Role.objects.filter(name__iexact=name).exclude(pk=role.pk).exists():
        messages.error(request, f'A role named "{name}" already exists.')
        return redirect(back)

    if role.pk:
        perms = normalize_permissions(request.POST.getlist('permissions'))
    else:
        # New role: start empty or copy another role's permissions.
        template = Role.objects.filter(id=request.POST.get('copy_from') or 0).first()
        perms = normalize_permissions(template.permissions if template else ['dashboard.view'])
    if role.code == 'SUPER_ADMIN':
        perms = list(ALL_PERMISSIONS)  # the system administrator role is always complete
    old_perms = set(role.permissions or [])

    if role.pk and not request.user.is_superuser and getattr(request.user.profile, 'role_id', None) == role.pk \
            and 'role.edit' not in perms:
        messages.error(request, 'You cannot remove permission-editing rights from your own role.')
        return redirect(back)
    escalation = _beyond_own_rights(request, set(perms) - old_perms)
    if escalation:
        messages.error(request, 'You can only give rights that you hold yourself. Not allowed: '
                       + ', '.join(_labels(escalation)) + '.')
        return redirect(back)

    role.name = name[:100]
    role.description = request.POST.get('description', '').strip()
    if not role.pk:
        role.code = _role_code(name)
    try:
        role.level = min(max(int(request.POST.get('level', role.level or 20)), 1), 99) if role.code != 'SUPER_ADMIN' else 100
    except ValueError:
        role.level = role.level or 20
    role.permissions = perms
    role.save()

    added = sorted(set(perms) - old_perms)
    removed = sorted(old_perms - set(perms))
    log_activity(request, 'PERMISSION_CHANGE' if role_id else 'CREATE', module='Roles', obj=role,
                 description=f'{"Updated" if role_id else "Created"} role "{role.name}"',
                 changes={'added': _labels(added), 'removed': _labels(removed)})
    if role_id:
        messages.success(request, f'Role "{role.name}" saved. {role.members.count()} user(s) affected immediately.')
    else:
        messages.success(request, f'Role "{role.name}" created. Now tick what it may see and do.')
    return redirect(f'/roles/?role={role.id}')


@require_POST
@permission_required_code('role.delete')
def role_delete(request, role_id):
    role = get_object_or_404(Role, id=role_id)
    if role.is_system:
        messages.error(request, 'System roles cannot be deleted.')
    elif role.members.exists():
        messages.error(request, f'"{role.name}" is assigned to {role.members.count()} user(s). Reassign them first.')
    else:
        name = role.name
        log_activity(request, 'DELETE', module='Roles', obj=role, description=f'Deleted role "{name}"')
        role.delete()
        messages.success(request, f'Role "{name}" deleted.')
        return redirect('/roles/')
    return redirect(f'/roles/?role={role.id}')
