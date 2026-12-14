from collections import defaultdict
from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.db.models import Count, Sum
from django.shortcuts import render
from django.utils import timezone

from ..access import scope_notice, scoped_departments, scoped_documents, scoped_folders
from ..models import AuditLog, LoginLog
from django.shortcuts import redirect

from ..permissions import has_perm_code, home_url
from ..utils import format_size


def _growth(current, previous):
    if previous == 0:
        return None if current == 0 else 100
    return round((current - previous) * 100 / previous)


@login_required
def dashboard(request):
    user = request.user
    if not has_perm_code(user, 'dashboard.view'):
        # The dashboard is not part of this user's role: send them to their first permitted page.
        return redirect(home_url(user))
    docs = scoped_documents(user)
    departments = scoped_departments(user)
    folders = scoped_folders(user)

    # --- KPIs -------------------------------------------------------------
    now = timezone.localtime()
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    prev_month_start = (month_start - timedelta(days=1)).replace(day=1)
    docs_this_month = docs.filter(uploaded_at__gte=month_start).count()
    docs_prev_month = docs.filter(uploaded_at__gte=prev_month_start, uploaded_at__lt=month_start).count()
    total_documents = docs.count()
    storage_bytes = docs.aggregate(s=Sum('size_bytes'))['s'] or 0

    # --- Per-department breakdown (respecting scope) -------------------------
    dept_counts = dict(docs.order_by().values('department').annotate(c=Count('id')).values_list('department', 'c'))
    cat_rows = docs.values('department', 'category').annotate(c=Count('id')).order_by('department', '-c')
    cats_by_dept = defaultdict(list)
    for row in cat_rows:
        cats_by_dept[row['department']].append((row['category'] or 'Uncategorized', row['c']))
    dept_cards = []
    for dept in departments:
        dept_cards.append({
            'obj': dept,
            'doc_count': dept_counts.get(dept.id, 0),
            'categories': cats_by_dept.get(dept.id, [])[:4],
            'folder_count': folders.filter(department=dept).count(),
        })
    max_dept = max([d['doc_count'] for d in dept_cards] or [0]) or 1
    for d in dept_cards:
        d['pct'] = round(d['doc_count'] * 100 / max_dept)

    file_type_rows = list(docs.values('file_type').annotate(c=Count('id')).order_by('-c')[:6])
    for row in file_type_rows:
        row['pct'] = round(row['c'] * 100 / total_documents) if total_documents else 0

    # --- Activity feed --------------------------------------------------------
    if has_perm_code(user, 'log.activity.view'):
        recent_activity = AuditLog.objects.select_related('user').exclude(action='ACCESS_DENIED')[:8]
    else:
        recent_activity = AuditLog.objects.filter(user=user)[:8]

    security = None
    if has_perm_code(user, 'log.login.view'):
        since = timezone.now() - timedelta(hours=24)
        security = {
            'failed_24h': LoginLog.objects.filter(event='LOGIN_FAILED', created_at__gte=since).count(),
            'lockouts_24h': LoginLog.objects.filter(event='LOCKED_OUT', created_at__gte=since).count(),
            'logins_24h': LoginLog.objects.filter(event='LOGIN_SUCCESS', created_at__gte=since).count(),
        }

    context = {
        'page_title': 'Dashboard',
        'nav': 'dashboard',
        'departments': departments,
        'dept_cards': dept_cards,
        'total_documents': total_documents,
        'total_folders': folders.count(),
        'docs_this_month': docs_this_month,
        'doc_growth': _growth(docs_this_month, docs_prev_month),
        'storage_used': format_size(storage_bytes),
        'all_categories': sorted({c for c in docs.values_list('category', flat=True) if c}),
        'file_type_rows': file_type_rows,
        'recent_uploads': docs.select_related('department', 'uploaded_by')[:6],
        'recent_activity': recent_activity,
        'security': security,
        'scope_notice': scope_notice(user),
    }
    return render(request, 'archive_app/dashboard.html', context)
