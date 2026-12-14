"""Activity log and login log viewers with filtering and CSV export."""
import csv
from datetime import timedelta

from django.contrib.auth.models import User
from django.db.models import Count, Q
from django.http import StreamingHttpResponse
from django.shortcuts import render
from django.utils import timezone

from ..audit import log_activity
from ..models import AuditLog, LoginLog
from ..permissions import deny, get_user_department, has_perm_code, permission_required_code
from ..utils import paginate, parse_date


class _Echo:
    def write(self, value):
        return value


def _csv_response(filename, header, rows):
    writer = csv.writer(_Echo())

    def stream():
        yield '﻿'  # BOM so Excel opens UTF-8 correctly
        yield writer.writerow(header)
        for row in rows:
            yield writer.writerow(row)

    response = StreamingHttpResponse(stream(), content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


def _date_range(request, qs, field='created_at'):
    date_from = parse_date(request.GET.get('date_from'))
    date_to = parse_date(request.GET.get('date_to'))
    if date_from:
        qs = qs.filter(**{f'{field}__date__gte': date_from})
    if date_to:
        qs = qs.filter(**{f'{field}__date__lte': date_to})
    return qs


def _local(dt):
    return timezone.localtime(dt).strftime('%Y-%m-%d %H:%M:%S') if dt else ''


# ============================================
# ACTIVITY LOG
# ============================================
@permission_required_code('log.activity.view')
def activity_log(request):
    qs = AuditLog.objects.select_related('user')
    # Department-scoped viewers only see activity of users in their department.
    if not has_perm_code(request.user, 'document.view_all'):
        dept = get_user_department(request.user)
        qs = qs.filter(user__profile__department=dept) if dept else qs.filter(user=request.user)

    q = request.GET.get('q', '').strip()
    if q:
        qs = qs.filter(Q(description__icontains=q) | Q(object_repr__icontains=q) | Q(username__icontains=q)
                       | Q(ip_address__icontains=q))
    for param, field in (('user', 'user_id'), ('action', 'action'), ('module', 'module'), ('status', 'status')):
        if request.GET.get(param):
            qs = qs.filter(**{field: request.GET[param]})
    qs = _date_range(request, qs)

    if request.GET.get('export') == 'csv':
        if not has_perm_code(request.user, 'log.activity.export'):
            return deny(request, 'log.activity.export')
        log_activity(request, 'EXPORT', module='Audit', description=f'Exported activity log ({qs.count()} rows)')
        rows = ((_local(l.created_at), l.username or (l.user.username if l.user else ''), l.get_action_display(),
                 l.module, l.object_repr, l.description, l.get_status_display(), l.ip_address or '',
                 l.request_method, l.request_path) for l in qs.iterator())
        return _csv_response(f'activity-log-{timezone.localdate():%Y%m%d}.csv',
                             ['Timestamp', 'User', 'Action', 'Module', 'Object', 'Description', 'Status',
                              'IP Address', 'Method', 'Path'], rows)

    since = timezone.now() - timedelta(hours=24)
    context = {
        'page_title': 'Activity Log',
        'nav': 'activity_log',
        'page': paginate(request, qs, 30),
        'actions': AuditLog.ACTION_TYPES,
        'modules': AuditLog.objects.exclude(module='').values_list('module', flat=True).distinct().order_by('module'),
        'users': User.objects.filter(audit_logs__isnull=False).distinct().order_by('username'),
        'stats': {
            'today': AuditLog.objects.filter(created_at__gte=since).count(),
            'uploads': AuditLog.objects.filter(created_at__gte=since, action='UPLOAD').count(),
            'downloads': AuditLog.objects.filter(created_at__gte=since, action='DOWNLOAD').count(),
            'denied': AuditLog.objects.filter(created_at__gte=since, action='ACCESS_DENIED').count(),
        },
        'filters_active': any(request.GET.get(k) for k in
                              ('q', 'user', 'action', 'module', 'status', 'date_from', 'date_to')),
    }
    return render(request, 'archive_app/logs/activity_log.html', context)


# ============================================
# LOGIN LOG
# ============================================
@permission_required_code('log.login.view')
def login_log(request):
    qs = LoginLog.objects.select_related('user')
    q = request.GET.get('q', '').strip()
    if q:
        qs = qs.filter(Q(username__icontains=q) | Q(ip_address__icontains=q) | Q(browser__icontains=q)
                       | Q(reason__icontains=q))
    if request.GET.get('event'):
        qs = qs.filter(event=request.GET['event'])
    if request.GET.get('result') == 'failed':
        qs = qs.filter(event__in=['LOGIN_FAILED', 'LOCKED_OUT', 'INACTIVE'])
    elif request.GET.get('result') == 'success':
        qs = qs.filter(event='LOGIN_SUCCESS')
    qs = _date_range(request, qs)

    if request.GET.get('export') == 'csv':
        if not has_perm_code(request.user, 'log.login.export'):
            return deny(request, 'log.login.export')
        log_activity(request, 'EXPORT', module='Audit', description=f'Exported login log ({qs.count()} rows)')
        rows = ((_local(l.created_at), l.username, l.get_event_display(), l.reason, l.ip_address or '',
                 l.browser, l.os, l.device, l.user_agent) for l in qs.iterator())
        return _csv_response(f'login-log-{timezone.localdate():%Y%m%d}.csv',
                             ['Timestamp', 'Username', 'Event', 'Reason', 'IP Address', 'Browser', 'OS', 'Device',
                              'User Agent'], rows)

    since = timezone.now() - timedelta(hours=24)
    recent = LoginLog.objects.filter(created_at__gte=since)
    context = {
        'page_title': 'Login Log',
        'nav': 'login_log',
        'page': paginate(request, qs, 30),
        'events': LoginLog.EVENT_CHOICES,
        'stats': {
            'success': recent.filter(event='LOGIN_SUCCESS').count(),
            'failed': recent.filter(event='LOGIN_FAILED').count(),
            'locked': recent.filter(event='LOCKED_OUT').count(),
            'unique_users': recent.filter(event='LOGIN_SUCCESS').values('user').distinct().count(),
        },
        'suspicious_ips': (recent.filter(event='LOGIN_FAILED').exclude(ip_address=None)
                           .values('ip_address').annotate(c=Count('id')).filter(c__gte=3).order_by('-c')[:5]),
        'filters_active': any(request.GET.get(k) for k in ('q', 'event', 'result', 'date_from', 'date_to')),
    }
    return render(request, 'archive_app/logs/login_log.html', context)
