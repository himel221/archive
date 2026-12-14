from django.shortcuts import render


def handler403(request, exception=None):
    return render(request, 'archive_app/errors/403.html', status=403)


def handler404(request, exception=None):
    return render(request, 'archive_app/errors/404.html', status=404)


def handler500(request):
    return render(request, 'archive_app/errors/500.html', status=500)


def csrf_failure(request, reason=''):
    return render(request, 'archive_app/errors/403.html', {
        'message': 'Your session security token has expired or is invalid. Please go back, refresh the page and try again.',
    }, status=403)
