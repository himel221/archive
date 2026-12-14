from django.core.paginator import Paginator
from django.utils import timezone


def format_size(num_bytes):
    num_bytes = num_bytes or 0
    for unit in ('B', 'KB', 'MB', 'GB'):
        if num_bytes < 1024 or unit == 'GB':
            return f"{num_bytes:.0f} {unit}" if unit == 'B' else f"{num_bytes:.1f} {unit}"
        num_bytes /= 1024
    return f"{num_bytes:.1f} TB"


def paginate(request, queryset, per_page=25):
    try:
        per_page = min(max(int(request.GET.get('per_page', per_page)), 10), 200)
    except (TypeError, ValueError):
        pass
    paginator = Paginator(queryset, per_page)
    return paginator.get_page(request.GET.get('page'))


def is_ajax(request):
    return request.headers.get('X-Requested-With') == 'XMLHttpRequest'


def serialize_document(doc):
    local = timezone.localtime(doc.uploaded_at) if doc.uploaded_at else None
    return {
        'id': doc.id,
        'name': doc.name,
        'file_type': (doc.file_type or '').upper(),
        'size': doc.size or '',
        'date': doc.date.strftime('%d %b %Y') if doc.date else '',
        'category': doc.category or 'Uncategorized',
        'folder': doc.folder_name or (doc.folder.name if doc.folder_id else 'General'),
        'folder_id': doc.folder_id,
        'department': doc.department.name if doc.department_id else None,
        'department_id': doc.department_id,
        'uploaded_by': (doc.uploaded_by.get_full_name() or doc.uploaded_by.username) if doc.uploaded_by_id else 'Unknown',
        'uploaded_at': local.strftime('%d %b %Y, %H:%M') if local else '',
        'status': doc.get_status_display(),
        'is_confidential': doc.is_confidential,
        'data': doc.data or '',
        'has_file': bool(doc.file),
        'file_ext': doc.extension,
    }


def parse_date(value):
    from datetime import datetime
    try:
        return datetime.strptime(value, '%Y-%m-%d').date() if value else None
    except ValueError:
        return None
