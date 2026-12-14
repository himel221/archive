from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.debug import sensitive_post_parameters

from ..audit import (LOCKOUT_THRESHOLD, is_locked_out, lockout_remaining_minutes, log_activity,
                     log_login, recent_failures)
from ..models import Notification, Role
from ..permissions import DEFAULT_SIGNUP_ROLE, has_perm_code


def _safe_next(request, fallback='/dashboard/'):
    nxt = request.POST.get('next') or request.GET.get('next')
    if nxt and url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()},
                                               require_https=request.is_secure()):
        return nxt
    return fallback


# ============================================
# LOGIN
# ============================================
@sensitive_post_parameters('password')
@csrf_protect
@never_cache
def login_view(request):
    if request.user.is_authenticated:
        return redirect('/dashboard/')

    context = {'next': request.GET.get('next', '')}
    if request.method != 'POST':
        return render(request, 'archive_app/login.html', context)

    username = request.POST.get('username', '').strip()
    password = request.POST.get('password', '')
    remember = request.POST.get('remember') == 'on'
    context.update({'username': username, 'next': request.POST.get('next', '')})

    if not username or not password:
        messages.error(request, 'Please enter both username and password.')
        return render(request, 'archive_app/login.html', context, status=400)

    # Brute-force protection: refuse to even check the password while locked.
    if is_locked_out(username):
        minutes = lockout_remaining_minutes(username)
        existing = User.objects.filter(username__iexact=username).first()
        log_login(request, 'LOCKED_OUT', username, user=existing, reason='Attempt during lockout period')
        messages.error(request, f'This account is temporarily locked due to repeated failed sign-in attempts. '
                                f'Try again in about {minutes} minute(s) or contact your administrator.')
        return render(request, 'archive_app/login.html', context, status=403)

    # Distinguish deactivated / pending accounts (only when the password is correct).
    existing = User.objects.filter(username__iexact=username).first()
    if existing is not None and not existing.is_active and existing.check_password(password):
        profile = getattr(existing, 'profile', None)
        pending = profile is not None and profile.approved_at is None
        reason = 'Pending administrator approval' if pending else 'Account deactivated'
        log_login(request, 'INACTIVE', existing.username, user=existing, reason=reason)
        messages.warning(request, 'Your account is awaiting administrator approval.' if pending
                         else 'Your account has been deactivated. Please contact your administrator.')
        return render(request, 'archive_app/login.html', context, status=403)

    user = authenticate(request, username=existing.username if existing else username, password=password)
    if user is None:
        remaining = LOCKOUT_THRESHOLD - recent_failures(username)
        msg = 'Invalid username or password.'
        if existing is not None and 0 < remaining <= 2:
            msg += f' {remaining} attempt(s) remaining before the account is temporarily locked.'
        messages.error(request, msg)
        return render(request, 'archive_app/login.html', context, status=401)

    login(request, user)  # fires user_logged_in -> LoginLog
    if not remember:
        request.session.set_expiry(0)  # expire on browser close
    else:
        request.session.set_expiry(getattr(settings, 'SESSION_COOKIE_AGE', 60 * 60 * 8))

    messages.success(request, f'Welcome back, {user.get_full_name() or user.username}.')
    return redirect(_safe_next(request))


# ============================================
# LOGOUT
# ============================================
def logout_view(request):
    if request.user.is_authenticated:
        logout(request)  # fires user_logged_out -> LoginLog
        messages.info(request, 'You have been signed out securely.')
    return redirect('/login/')


# ============================================
# REGISTER (self-service, pending approval)
# ============================================
@sensitive_post_parameters('password', 'confirm_password')
@csrf_protect
@never_cache
def register_view(request):
    if request.user.is_authenticated:
        return redirect('/dashboard/')
    if not getattr(settings, 'ARCHIVE_ALLOW_SELF_REGISTRATION', True):
        messages.info(request, 'Self-registration is disabled. Please contact your system administrator.')
        return redirect('/login/')

    if request.method != 'POST':
        return render(request, 'archive_app/register.html')

    data = {k: request.POST.get(k, '').strip() for k in
            ('username', 'email', 'first_name', 'last_name', 'employee_id', 'designation')}
    password = request.POST.get('password', '')
    confirm = request.POST.get('confirm_password', '')

    errors = []
    if not data['first_name']:
        errors.append('First name is required.')
    if len(data['username']) < 3:
        errors.append('Username must be at least 3 characters.')
    elif not data['username'].replace('_', '').replace('.', '').replace('-', '').isalnum():
        errors.append('Username may contain only letters, numbers, dots, hyphens and underscores.')
    elif User.objects.filter(username__iexact=data['username']).exists():
        errors.append('That username is already taken.')
    try:
        validate_email(data['email'])
        if User.objects.filter(email__iexact=data['email']).exists():
            errors.append('That email address is already registered.')
    except ValidationError:
        errors.append('Please enter a valid email address.')
    if password != confirm:
        errors.append('Passwords do not match.')
    else:
        try:
            validate_password(password, user=User(username=data['username'], email=data['email'],
                                                  first_name=data['first_name']))
        except ValidationError as exc:
            errors.extend(exc.messages)
    if request.POST.get('agree_terms') != 'on':
        errors.append('You must accept the acceptable-use policy.')

    if errors:
        for e in errors:
            messages.error(request, e)
        return render(request, 'archive_app/register.html', {'form': data}, status=400)

    requires_approval = getattr(settings, 'ARCHIVE_REGISTRATION_REQUIRES_APPROVAL', True)
    user = User.objects.create_user(
        username=data['username'], email=data['email'], password=password,
        first_name=data['first_name'], last_name=data['last_name'],
        is_active=not requires_approval,
    )
    profile = user.profile
    profile.role = Role.objects.filter(code=DEFAULT_SIGNUP_ROLE).first()
    profile.employee_id = data['employee_id'] or None
    profile.designation = data['designation'] or None
    profile.save()

    log_activity(request, 'CREATE', module='Users', obj=user, user=user,
                 description=f'Self-registration by {user.username}'
                             + (' (pending approval)' if requires_approval else ''))

    if requires_approval:
        for admin in User.objects.filter(is_active=True):
            if has_perm_code(admin, 'user.approve'):
                Notification.objects.create(
                    user=admin, notification_type='INFO',
                    message=f'New account request from {user.get_full_name() or user.username} awaits approval.',
                    link='/users/?status=pending',
                )
        messages.success(request, 'Your account request has been submitted. '
                                  'You can sign in once an administrator approves it.')
    else:
        messages.success(request, 'Account created successfully. Please sign in.')
    return redirect('/login/')
