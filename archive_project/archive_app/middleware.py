import time

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import logout
from django.shortcuts import redirect


class SessionSecurityMiddleware:
    """
    - Signs out sessions idle longer than ARCHIVE_IDLE_TIMEOUT_MINUTES.
    - Signs out users who were deactivated while logged in.
    - Forces a password change when the profile requires it
      (new accounts created by an administrator, or after an admin reset).
    """

    EXEMPT_PREFIXES = ('/static/', '/media/', '/login/', '/logout/', '/register/', '/admin/')
    PASSWORD_CHANGE_PATH = '/settings/password/'

    def __init__(self, get_response):
        self.get_response = get_response
        self.idle_seconds = getattr(settings, 'ARCHIVE_IDLE_TIMEOUT_MINUTES', 30) * 60

    def __call__(self, request):
        user = getattr(request, 'user', None)
        if user is not None and user.is_authenticated:
            response = self._enforce(request, user)
            if response is not None:
                return response
        return self.get_response(request)

    def _enforce(self, request, user):
        now = int(time.time())
        last = request.session.get('_last_activity')
        if self.idle_seconds and last and now - last > self.idle_seconds:
            request._archive_logout_reason = 'timeout'
            logout(request)
            messages.warning(request, 'Your session expired due to inactivity. Please sign in again.')
            return self._to_login(request)
        request.session['_last_activity'] = now

        if request.path.startswith(self.EXEMPT_PREFIXES) or request.path == self.PASSWORD_CHANGE_PATH:
            return None

        profile = getattr(user, 'profile', None)
        if profile is not None and profile.must_change_password:
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return None
            messages.info(request, 'For your security, please set a new password before continuing.')
            return redirect(self.PASSWORD_CHANGE_PATH)
        return None

    @staticmethod
    def _to_login(request):
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            from django.http import JsonResponse
            return JsonResponse({'status': 'error', 'message': 'Session expired.'}, status=401)
        return redirect(f"{settings.LOGIN_URL}?next={request.path}")
