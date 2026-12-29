"""Part 1 of 3: add restaurants.owner_id, allowing NULL for now.

The 500 existing restaurants have no owner yet. A required (NOT NULL) column
can't be added to a table that already has rows, so it starts optional.
0005 fills it in, and 0006 makes it required.
"""

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('restaurants', '0003_match_final_erd'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name='restaurant',
            name='owner',
            field=models.ForeignKey(
                null=True,
                limit_choices_to={'user_type': 'staff'},
                on_delete=django.db.models.deletion.PROTECT,
                related_name='owned_restaurants',
                to=settings.AUTH_USER_MODEL,
            ),
        ),
    ]
