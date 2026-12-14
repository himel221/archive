from django.conf import settings

from .models import Notification
from .permissions import PermissionMap, get_user_department, get_user_role


def archive(request):
    """Globals available in every template."""
    ctx = {
        'BRAND_NAME': getattr(settings, 'ARCHIVE_BRAND_NAME', 'Digital Archive'),
        'ORG_NAME': getattr(settings, 'ARCHIVE_ORG_NAME', ''),
        'APP_VERSION': getattr(settings, 'ARCHIVE_VERSION', '4.0'),
    }
    user = getattr(request, 'user', None)
    if user is not None and user.is_authenticated:
        ctx.update({
            'can': PermissionMap(user),
            'current_role': get_user_role(user),
            'current_department': get_user_department(user),
            'unread_notifications_count': Notification.objects.filter(user=user, is_read=False).count(),
            'recent_notifications': Notification.objects.filter(user=user).order_by('-created_at')[:8],
        })
    return ctx
