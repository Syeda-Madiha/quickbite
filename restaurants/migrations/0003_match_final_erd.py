import django.contrib.gis.db.models.fields
import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models
from django.db.models.functions import Length


def carry_over_old_rows(apps, schema_editor):
    Restaurant = apps.get_model('restaurants', 'Restaurant')
    Branch = apps.get_model('restaurants', 'Branch')
    MenuItem = apps.get_model('restaurants', 'MenuItem')
    User = apps.get_model('accounts', 'User')

    # Only 'active' and 'inactive' are left.
    Restaurant.objects.exclude(status='active').update(status='inactive')

    # Every restaurant now needs the admin who added it. Old ones get the first admin.
    if Restaurant.objects.exists():
        admin = User.objects.filter(models.Q(is_superuser=True) | models.Q(user_type='admin')).order_by('id').first()
        if admin is None:
            raise RuntimeError('Create an admin user first: restaurants need one for onboarded_by.')
        Restaurant.objects.update(onboarded_by=admin)

    # A branch now keeps its own address, not a row in the addresses table.
    for branch in Branch.objects.select_related('old_address'):
        branch.address = f'{branch.old_address.line1}, {branch.old_address.city}'
        branch.location = branch.old_address.location
        branch.save(update_fields=['address', 'location'])

    # PostgreSQL would cut longer text off without a warning, so stop instead.
    if MenuItem.objects.annotate(size=Length('description')).filter(size__gt=1000).exists():
        raise RuntimeError('Shorten the menu item descriptions that are over 1000 characters first.')

    schema_editor.execute('SET CONSTRAINTS ALL IMMEDIATE')


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0002_user_type_remove_customers"),
        ("restaurants", "0002_branch_delivery_fee_restaurantstaff_role"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.RenameField(
            model_name="branch",
            old_name="address",
            new_name="old_address",
        ),
        migrations.AddField(
            model_name="branch",
            name="address",
            field=models.CharField(max_length=255, null=True),
        ),
        migrations.AddField(
            model_name="branch",
            name="location",
            field=django.contrib.gis.db.models.fields.PointField(geography=True, null=True, srid=4326),
        ),
        migrations.AddField(
            model_name="restaurant",
            name="onboarded_by",
            field=models.ForeignKey(
                db_column="onboarded_by",
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="onboarded_restaurants",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddField(
            model_name="branch",
            name="created_at",
            field=models.DateTimeField(auto_now_add=True, default=django.utils.timezone.now),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="branch",
            name="updated_at",
            field=models.DateTimeField(auto_now=True),
        ),
        migrations.AddField(
            model_name="menuitem",
            name="created_at",
            field=models.DateTimeField(auto_now_add=True, default=django.utils.timezone.now),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="menuitem",
            name="prep_minutes",
            field=models.PositiveIntegerField(
                default=15, help_text="Time to prepare this item"
            ),
        ),
        migrations.AddField(
            model_name="menuitem",
            name="updated_at",
            field=models.DateTimeField(auto_now=True),
        ),
        migrations.AddField(
            model_name="restaurant",
            name="created_at",
            field=models.DateTimeField(auto_now_add=True, default=django.utils.timezone.now),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="restaurant",
            name="updated_at",
            field=models.DateTimeField(auto_now=True),
        ),
        migrations.RunPython(carry_over_old_rows, migrations.RunPython.noop),
        migrations.RemoveField(
            model_name="branch",
            name="old_address",
        ),
        migrations.AlterField(
            model_name="branch",
            name="address",
            field=models.CharField(max_length=255),
        ),
        migrations.AlterField(
            model_name="branch",
            name="location",
            field=django.contrib.gis.db.models.fields.PointField(geography=True, srid=4326),
        ),
        migrations.AlterField(
            model_name="restaurant",
            name="onboarded_by",
            field=models.ForeignKey(
                db_column="onboarded_by",
                on_delete=django.db.models.deletion.PROTECT,
                related_name="onboarded_restaurants",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.RemoveField(
            model_name="branch",
            name="delivery_fee",
        ),
        migrations.RemoveField(
            model_name="restaurant",
            name="commission_rate",
        ),
        migrations.RemoveField(
            model_name="restaurantstaff",
            name="role",
        ),
        migrations.AlterField(
            model_name="branch",
            name="id",
            field=models.AutoField(
                auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
            ),
        ),
        migrations.AlterField(
            model_name="menuitem",
            name="description",
            field=models.CharField(blank=True, max_length=1000, null=True),
        ),
        migrations.AlterField(
            model_name="menuitem",
            name="id",
            field=models.AutoField(
                auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
            ),
        ),
        migrations.AlterField(
            model_name="menuitem",
            name="image_url",
            field=models.URLField(blank=True, max_length=2048, null=True),
        ),
        migrations.AlterField(
            model_name="menuitem",
            name="name",
            field=models.CharField(max_length=150),
        ),
        migrations.AlterField(
            model_name="restaurant",
            name="id",
            field=models.AutoField(
                auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
            ),
        ),
        migrations.AlterField(
            model_name="restaurant",
            name="logo_url",
            field=models.URLField(blank=True, max_length=2048, null=True),
        ),
        migrations.AlterField(
            model_name="restaurant",
            name="name",
            field=models.CharField(max_length=150),
        ),
        migrations.AlterField(
            model_name="restaurant",
            name="status",
            field=models.CharField(
                choices=[("active", "Active"), ("inactive", "Inactive")],
                default="active",
                max_length=20,
            ),
        ),
        migrations.AlterField(
            model_name="restaurantstaff",
            name="id",
            field=models.AutoField(
                auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
            ),
        ),
        migrations.AddConstraint(
            model_name="restaurant",
            constraint=models.CheckConstraint(
                condition=models.Q(("status__in", ["active", "inactive"])),
                name="restaurant_status_is_defined",
            ),
        ),
    ]
