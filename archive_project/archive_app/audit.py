"""
Audit trail helpers: activity logging, login logging and brute-force lockout.

Every write goes through `log_activity` / `log_login` so the format stays
consistent. Logging must never break the request, so all helpers swallow and
report their own errors through the standard `logging` module.
"""
import logging
import re
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed
from django.dispatch import receiver
from django.utils import timezone

from .models import AuditLog, LoginLog, Notification

logger = logging.getLogger('archive.audit')

LOCKOUT_THRESHOLD = getattr(settings, 'ARCHIVE_LOCKOUT_THRESHOLD', 5)
LOCKOUT_MINUTES = getattr(settings, 'ARCHIVE_LOCKOUT_MINUTES', 15)


# ---------------------------------------------------------------------------
# Request metadata
# ---------------------------------------------------------------------------
def get_client_ip(request):
    if request is None:
        return None
    if getattr(settings, 'ARCHIVE_TRUST_X_FORWARDED_FOR', False):
        forwarded = request.META.get('HTTP_X_FORWARDED_FOR')
        if forwarded:
            return forwarded.split(',')[0].strip() or None
    return request.META.get('REMOTE_ADDR') or None


def get_user_agent(request):
    if request is None:
        return ''
    return (request.META.get('HTTP_USER_AGENT') or '')[:500]


_BROWSERS = [
    ('Edge', r'Edg(?:e|A|iOS)?/([\d.]+)'),
    ('Opera', r'OPR/([\d.]+)'),
    ('Chrome', r'Chrome/([\d.]+)'),
    ('Firefox', r'Firefox/([\d.]+)'),
    ('Safari', r'Version/([\d.]+).*Safari'),
]
_OSES = [
    ('Windows', r'Windows NT'),
    ('Android', r'Android'),
    ('iOS', r'iPhone|iPad|iPod'),
    ('macOS', r'Mac OS X'),
    ('Linux', r'Linux'),
]


def parse_user_agent(ua):
    """Lightweight UA parser -> (browser, os, device)."""
    browser = 'Other'
    for name, pattern in _BROWSERS:
        m = re.search(pattern, ua or '')
        if m:
            browser = f"{name} {m.group(1).split('.')[0]}"
            break
    os_name = 'Other'
    for name, pattern in _OSES:
        if re.search(pattern, ua or ''):
            os_name = name
            break
    ua_l = (ua or '').lower()
    if 'ipad' in ua_l or 'tablet' in ua_l:
        device = 'Tablet'
    elif 'mobi' in ua_l or 'iphone' in ua_l or 'android' in ua_l:
        device = 'Mobile'
    else:
        device = 'Desktop'
    return browser, os_name, device


# ---------------------------------------------------------------------------
# Activity log
# ---------------------------------------------------------------------------
def log_activity(request, action, *, module='', obj=None, description='', changes=None,
                 status='SUCCESS', user=None):
    """Record a single activity log entry."""
    try:
        if user is None and request is not None and getattr(request, 'user', None) is not None:
            user = request.user if request.user.is_authenticated else None
        AuditLog.objects.create(
            user=user,
            username=user.get_username() if user else '',
            action=action,
            module=module,
            model_name=obj.__class__.__name__ if obj is not None else '',
            object_id=getattr(obj, 'pk', None) if obj is not None else None,
            object_repr=str(obj)[:255] if obj is not None else '',
            description=description[:2000],
            changes=changes or {},
            status=status,
            ip_address=get_client_ip(request),
            user_agent=get_user_agent(request),
            request_method=request.method if request is not None else '',
            request_path=request.path[:500] if request is not None else '',
        )
    except Exception:  # pragma: no cover - logging must never break a request
        logger.exception('Failed to write activity log entry')


def diff_fields(instance, new_values):
    """Return {field: [old, new]} for values that change; used for UPDATE logs."""
    changes = {}
    for field, new in new_values.items():
        old = getattr(instance, field, None)
        old_cmp = getattr(old, 'pk', old)
        new_cmp = getattr(new, 'pk', new)
        if old_cmp != new_cmp:
            changes[field] = [str(old) if old is not None else None, str(new) if new is not None else None]
    return changes


# ---------------------------------------------------------------------------
# Login log
# ---------------------------------------------------------------------------
def log_login(request, event, username, user=None, reason=''):
    try:
        ua = get_user_agent(request)
        browser, os_name, device = parse_user_agent(ua)
        session_key = ''
        if request is not None and hasattr(request, 'session'):
            session_key = request.session.session_key or ''
        LoginLog.objects.create(
            user=user,
            username=(username or '')[:150],
            event=event,
            reason=reason[:255],
            ip_address=get_client_ip(request),
            user_agent=ua,
            browser=browser,
            os=os_name,
            device=device,
            session_key=session_key,
        )
    except Exception:  # pragma: no cover
        logger.exception('Failed to write login log entry')


def recent_failures(username):
    """Failed attempts for `username` since the last success, within the lockout window."""
    window_start = timezone.now() - timedelta(minutes=LOCKOUT_MINUTES)
    last_success = (
        LoginLog.objects.filter(username__iexact=username, event='LOGIN_SUCCESS', created_at__gte=window_start)
        .order_by('-created_at').values_list('created_at', flat=True).first()
    )
    since = max(window_start, last_success) if last_success else window_start
    return LoginLog.objects.filter(
        username__iexact=username, event='LOGIN_FAILED', created_at__gt=since,
    ).count()


def is_locked_out(username):
    """True while the account has hit the failure threshold inside the window."""
    if not username:
        return False
    return recent_failures(username) >= LOCKOUT_THRESHOLD


def lockout_remaining_minutes(username):
    window_start = timezone.now() - timedelta(minutes=LOCKOUT_MINUTES)
    failures = list(
        LoginLog.objects.filter(username__iexact=username, event='LOGIN_FAILED', created_at__gte=window_start)
        .order_by('-created_at').values_list('created_at', flat=True)[:LOCKOUT_THRESHOLD]
    )
    if len(failures) < LOCKOUT_THRESHOLD:
        return 0
    unlock_at = failures[-1] + timedelta(minutes=LOCKOUT_MINUTES)
    return max(1, int((unlock_at - timezone.now()).total_seconds() // 60) + 1)


# ---------------------------------------------------------------------------
# Signal receivers - capture every auth event, whichever view triggers it
# ---------------------------------------------------------------------------
@receiver(user_logged_in)
def _on_logged_in(sender, request, user, **kwargs):
    log_login(request, 'LOGIN_SUCCESS', user.get_username(), user=user)


@receiver(user_logged_out)
def _on_logged_out(sender, request, user, **kwargs):
    if user is None:
        return
    reason = getattr(request, '_archive_logout_reason', None)
    event = 'SESSION_TIMEOUT' if reason == 'timeout' else 'LOGOUT'
    log_login(request, event, user.get_username(), user=user,
              reason='Idle session expired' if reason == 'timeout' else '')


@receiver(user_login_failed)
def _on_login_failed(sender, credentials, request=None, **kwargs):
    from django.contrib.auth.models import User

    username = (credentials or {}).get('username', '')
    user = User.objects.filter(username__iexact=username).first() if username else None
    log_login(request, 'LOGIN_FAILED', username, user=user,
              reason='Invalid credentials' if user else 'Unknown username')
    if user and recent_failures(username) == LOCKOUT_THRESHOLD:
        log_login(request, 'LOCKED_OUT', username, user=user,
                  reason=f'{LOCKOUT_THRESHOLD} failed attempts - locked for {LOCKOUT_MINUTES} minutes')
        Notification.objects.create(
            user=user,
            notification_type='WARNING',
            message=(f'Security alert: your account was temporarily locked after {LOCKOUT_THRESHOLD} '
                     f'failed sign-in attempts from IP {get_client_ip(request) or "unknown"}.'),
            link='/settings/?tab=security',
        )
