from django.apps import AppConfig


class ArchiveAppConfig(AppConfig):
    name = 'archive_app'
    verbose_name = 'Digital Archive'
    default_auto_field = 'django.db.models.BigAutoField'

    def ready(self):
        from . import audit  # noqa: F401  (registers auth signal receivers)
