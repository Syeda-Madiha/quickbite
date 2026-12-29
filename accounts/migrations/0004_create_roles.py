"""A data migration: it adds rows, not tables or columns.

It makes sure the four roles exist on every database: yours, a teammate's,
and the empty test database that `manage.py test` builds. Before this, the
roles were only made by hand in the admin, so a new database had none.
"""

from django.db import migrations

# Written out here on purpose, not imported from accounts.models: a migration
# must keep working in the future even if the model code changes.
ROLE_NAMES = ['Customer', 'Restaurant owner', 'Rider', 'Admin']


def create_roles(apps, schema_editor):
    # apps.get_model gives the model as it was at this point in the migration
    # history, which is the safe way to use models inside a migration.
    Group = apps.get_model('auth', 'Group')
    for name in ROLE_NAMES:
        # get_or_create: your database already has these four, so nothing changes there.
        Group.objects.get_or_create(name=name)


class Migration(migrations.Migration):
    dependencies = [
        ('accounts', '0003_match_final_erd'),
        ('auth', '0012_alter_user_first_name_max_length'),
    ]

    operations = [
        # Undoing this migration leaves the roles in place (noop): users may already
        # belong to them, and deleting a role would silently take their permissions away.
        migrations.RunPython(create_roles, migrations.RunPython.noop),
    ]
