import json

from django import template
from django.utils.html import format_html
from django.utils.safestring import mark_safe

register = template.Library()

FILE_KINDS = {
    'pdf': ('pdf', 'fa-file-pdf'),
    'jpg': ('image', 'fa-file-image'), 'jpeg': ('image', 'fa-file-image'), 'png': ('image', 'fa-file-image'),
    'gif': ('image', 'fa-file-image'), 'webp': ('image', 'fa-file-image'),
    'mp4': ('video', 'fa-file-video'), 'mp3': ('audio', 'fa-file-audio'),
    'doc': ('word', 'fa-file-word'), 'docx': ('word', 'fa-file-word'),
    'xls': ('excel', 'fa-file-excel'), 'xlsx': ('excel', 'fa-file-excel'),
    'ppt': ('ppt', 'fa-file-powerpoint'), 'pptx': ('ppt', 'fa-file-powerpoint'),
    'txt': ('text', 'fa-file-lines'), 'csv': ('text', 'fa-file-csv'),
}

ACTION_ICONS = {
    'CREATE': 'fa-plus', 'UPDATE': 'fa-pen', 'DELETE': 'fa-trash', 'VIEW': 'fa-eye',
    'DOWNLOAD': 'fa-download', 'UPLOAD': 'fa-upload', 'LOGIN': 'fa-right-to-bracket',
    'LOGOUT': 'fa-right-from-bracket', 'EXPORT': 'fa-file-export', 'IMPORT': 'fa-file-import',
    'APPROVE': 'fa-check', 'REJECT': 'fa-xmark', 'ACTIVATE': 'fa-user-check', 'DEACTIVATE': 'fa-user-slash',
    'PASSWORD_CHANGE': 'fa-key', 'PASSWORD_RESET': 'fa-key', 'PERMISSION_CHANGE': 'fa-user-shield',
    'ACCESS_DENIED': 'fa-ban', 'SEARCH': 'fa-magnifying-glass',
    'LOGIN_SUCCESS': 'fa-right-to-bracket', 'LOGIN_FAILED': 'fa-circle-xmark', 'LOCKED_OUT': 'fa-lock',
    'INACTIVE': 'fa-user-clock', 'SESSION_TIMEOUT': 'fa-hourglass-end', 'FORCED_LOGOUT': 'fa-power-off',
}


@register.simple_tag
def file_icon(type_or_name, size=''):
    ext = str(type_or_name or '').rsplit('.', 1)[-1].lower()
    kind, icon = FILE_KINDS.get(ext, ('', 'fa-file'))
    return format_html('<span class="file-icon {} {}"><i class="fa-solid {}"></i></span>', kind, size, icon)


@register.filter
def action_icon(action):
    return ACTION_ICONS.get(action, 'fa-circle')


@register.filter
def initials(user):
    if not user:
        return '?'
    first, last = (user.first_name or '').strip(), (user.last_name or '').strip()
    if first and last:
        return (first[0] + last[0]).upper()
    if first:
        return first[:2].upper()
    return (user.username or '?')[:2].upper()


@register.filter
def display_name(user):
    """Full name, else username, else an em dash (safe for NULL foreign keys)."""
    if not user:
        return '—'
    return user.get_full_name() or user.get_username()


@register.simple_tag
def avatar(user, size=''):
    profile = getattr(user, 'profile', None)
    pic = getattr(profile, 'profile_picture', None)
    if pic:
        return format_html('<span class="avatar {}"><img src="{}" alt=""></span>', size, pic.url)
    return format_html('<span class="avatar {}">{}</span>', size, initials(user))


@register.filter
def status_class(status):
    return {
        'APPROVED': 'badge-success', 'PENDING': 'badge-warning', 'REJECTED': 'badge-danger',
        'ARCHIVED': 'badge-purple', 'DRAFT': '', 'SUCCESS': 'badge-success', 'FAILED': 'badge-danger',
    }.get(status, '')


@register.filter
def log_json(log):
    """Serialise an AuditLog entry for the details modal (output is auto-escaped into an attribute)."""
    from django.utils import timezone
    return json.dumps({
        't': timezone.localtime(log.created_at).strftime('%d %b %Y %H:%M:%S'),
        'u': log.username or '',
        'a': log.get_action_display(),
        'm': log.module or '',
        'oid': f"{log.model_name} #{log.object_id}" if log.object_id else (log.model_name or ''),
        'o': log.object_repr or '',
        'd': log.description or '',
        's': log.get_status_display(),
        'ip': log.ip_address or '',
        'r': f"{log.request_method} {log.request_path}".strip(),
        'ua': log.user_agent or '',
        'changes': log.changes or {},
    }, default=str)


@register.simple_tag(takes_context=True)
def sort_link(context, field, label):
    """Column header that toggles ascending/descending sort while keeping other filters."""
    request = context['request']
    current = request.GET.get('sort', '')
    params = request.GET.copy()
    new = f'-{field}' if current == field else field
    params['sort'] = new
    params.pop('page', None)
    icon = ''
    if current == field:
        icon = '<i class="fa-solid fa-arrow-up-short-wide"></i>'
    elif current == f'-{field}':
        icon = '<i class="fa-solid fa-arrow-down-wide-short"></i>'
    return format_html('<a href="?{}">{} {}</a>', params.urlencode(), label, mark_safe(icon))
