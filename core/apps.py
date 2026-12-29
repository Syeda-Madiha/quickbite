from django.apps import AppConfig


class CoreConfig(AppConfig):
    default_auto_field = 'django.db.models.AutoField'
    name = 'core'

    def ready(self):
        # Importing the module connects its signal receivers, which clear cached
        # restaurants and menus when they change.
        from . import cache  # noqa: F401
