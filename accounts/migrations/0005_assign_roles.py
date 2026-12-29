"""A data migration: add the "Restaurant staff" role, and give every user a role.

Before this, roles were only given at signup, so nearly every existing user
(including all the seeded fake ones) had none. Each user gets one role, based
on their user_type:

    customer                        -> Customer
    rider                           -> Rider
    admin                           -> Admin
    staff, and owns a restaurant    -> Restaurant owner
    staff, and doesn't own one      -> Restaurant staff
"""

from django.db import migrations

BATCH = 5000


def assign_roles(apps, schema_editor):
    Group = apps.get_model('auth', 'Group')
    User = apps.get_model('accounts', 'User')
    Restaurant = apps.get_model('restaurants', 'Restaurant')
    # The hidden table behind user.groups: one row per (user, role) pair.
    UserRole = User.groups.through

    roles = {}
    for name in ['Customer', 'Restaurant owner', 'Restaurant staff', 'Rider', 'Admin']:
        roles[name], _ = Group.objects.get_or_create(name=name)

    owner_ids = Restaurant.objects.values('owner_id')
    who_gets_what = {
        'Customer': User.objects.filter(user_type='customer'),
        'Rider': User.objects.filter(user_type='rider'),
        'Admin': User.objects.filter(user_type='admin'),
        'Restaurant owner': User.objects.filter(user_type='staff', id__in=owner_ids),
        'Restaurant staff': User.objects.filter(user_type='staff').exclude(id__in=owner_ids),
    }

    for role_name, users in who_gets_what.items():
        user_ids = list(users.values_list('id', flat=True))
        for start in range(0, len(user_ids), BATCH):
            UserRole.objects.bulk_create(
                [UserRole(user_id=user_id, group_id=roles[role_name].id) for user_id in user_ids[start:start + BATCH]],
                # A user who already has this role (e.g. someone who signed up as a
                # customer) is skipped instead of causing a "duplicate" error.
                ignore_conflicts=True,
            )


class Migration(migrations.Migration):
    dependencies = [
        ('accounts', '0004_create_roles'),
        # Needs Restaurant.owner to tell owners from other staff.
        ('restaurants', '0006_restaurant_owner_required'),
    ]

    operations = [
        # Undoing it leaves the roles and memberships in place: there's no way to
        # tell which memberships this migration added and which were added by hand.
        migrations.RunPython(assign_roles, migrations.RunPython.noop),
    ]
