"""Part 2 of 3: give every existing restaurant an owner.

The owner is one of the restaurant's own staff: of everyone in restaurant_staff
for any of its branches, the one with the lowest user id (the first one added).
"""

from django.db import migrations
from django.db.models import OuterRef, Subquery


def fill_owners(apps, schema_editor):
    Restaurant = apps.get_model('restaurants', 'Restaurant')
    RestaurantStaff = apps.get_model('restaurants', 'RestaurantStaff')

    # For each restaurant (OuterRef('pk')), the lowest staff user id across its branches.
    first_staff_member = (
        RestaurantStaff.objects
        .filter(branch__restaurant=OuterRef('pk'))
        .order_by('user_id')
        .values('user_id')[:1]
    )
    # One UPDATE statement for all restaurants, instead of 500 separate saves.
    Restaurant.objects.filter(owner__isnull=True).update(owner_id=Subquery(first_staff_member))

    # A restaurant with no staff at all can't get an owner this way, and 0006 would
    # then fail with a confusing NOT NULL error. Stop here with a clear message instead.
    missing = list(Restaurant.objects.filter(owner__isnull=True).values_list('name', flat=True)[:10])
    if missing:
        raise RuntimeError(
            'These restaurants have no staff, so no owner could be chosen: '
            f'{missing}. Add a restaurant_staff row for each, then run migrate again.'
        )


class Migration(migrations.Migration):
    dependencies = [
        ('restaurants', '0004_restaurant_owner'),
    ]

    operations = [
        # Undoing it does nothing here; undoing 0004 removes the whole column anyway.
        migrations.RunPython(fill_owners, migrations.RunPython.noop),
    ]
