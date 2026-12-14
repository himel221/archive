from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.static import serve

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include('archive_app.urls')),
]

# Only profile pictures are public media. Archived documents are NEVER served
# directly from /media/ - they are streamed through the permission-checked
# /api/download/<id>/ view. In production, configure the web server the same way.
if settings.DEBUG:
    urlpatterns += [
        re_path(r'^media/(?P<path>profile_pics/.*)$', serve, {'document_root': settings.MEDIA_ROOT}),
    ]

handler403 = 'archive_app.views.errors.handler403'
handler404 = 'archive_app.views.errors.handler404'
handler500 = 'archive_app.views.errors.handler500'
