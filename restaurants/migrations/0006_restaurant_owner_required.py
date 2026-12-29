"""Part 3 of 3: every restaurant has an owner now, so the column becomes NOT NULL."""

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('restaurants', '0005_fill_restaurant_owner'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AlterField(
            model_name='restaurant',
            name='owner',
            field=models.ForeignKey(
                limit_choices_to={'user_type': 'staff'},
                on_delete=django.db.models.deletion.PROTECT,
                related_name='owned_restaurants',
                to=settings.AUTH_USER_MODEL,
            ),
        ),
    ]
