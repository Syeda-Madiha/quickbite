from django.apps import AppConfig
from django.db.models.signals import post_migrate


class AccountsConfig(AppConfig):
    default_auto_field = 'django.db.models.AutoField'
    name = 'accounts'

    def ready(self):
        # ready() runs once when Django starts. Here we ask Django to call
        # sync_role_permissions after every `migrate` (the post_migrate signal),
        # so the roles always have the permissions listed in accounts/roles.py.
        from .roles import sync_role_permissions

        # sender=self: run once per migrate (for this app), not once for every app.
        post_migrate.connect(sync_role_permissions, sender=self, dispatch_uid='accounts.sync_role_permissions')
