from django.apps import AppConfig


class ApiConfig(AppConfig):
    """The JSON API (Django REST Framework). It has no models of its own: it shows
    the models of the other apps, with the same roles and ownership rules as the pages."""

    name = 'api'
