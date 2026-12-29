from django.apps import AppConfig


class RestaurantsConfig(AppConfig):
    default_auto_field = 'django.db.models.AutoField'
    name = 'restaurants'

    def ready(self):
        # Importing the module connects its signal receivers, which keep the
        # search index up to date when restaurants, branches or dishes change.
        from . import search  # noqa: F401
