import django.core.validators
import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


def carry_over_old_rows(apps, schema_editor):
    User = apps.get_model('accounts', 'User')
    Address = apps.get_model('accounts', 'Address')

    User.objects.filter(user_type='restaurant_staff').update(user_type='staff')
    User.objects.filter(status='suspended').update(status='blocked')

    # Addresses without a user belonged to branches, which now keep their own.
    Address.objects.filter(user__isnull=True).delete()
    for address in Address.objects.all():
        address.lat = round(address.location.y, 6)
        address.lng = round(address.location.x, 6)
        address.save(update_fields=['lat', 'lng'])

    schema_editor.execute('SET CONSTRAINTS ALL IMMEDIATE')


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0002_user_type_remove_customers"),
        # Branches must copy their address out of the addresses table first.
        ("restaurants", "0003_match_final_erd"),
    ]

    operations = [
        migrations.AlterModelManagers(
            name="user",
            managers=[],
        ),
        migrations.AddField(
            model_name="address",
            name="lat",
            field=models.DecimalField(decimal_places=6, max_digits=9, null=True),
        ),
        migrations.AddField(
            model_name="address",
            name="lng",
            field=models.DecimalField(decimal_places=6, max_digits=9, null=True),
        ),
        migrations.AddField(
            model_name="address",
            name="created_at",
            field=models.DateTimeField(auto_now_add=True, default=django.utils.timezone.now),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="address",
            name="updated_at",
            field=models.DateTimeField(auto_now=True),
        ),
        migrations.AddField(
            model_name="rider",
            name="created_at",
            field=models.DateTimeField(auto_now_add=True, default=django.utils.timezone.now),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="rider",
            name="updated_at",
            field=models.DateTimeField(auto_now=True),
        ),
        migrations.AddField(
            model_name="user",
            name="updated_at",
            field=models.DateTimeField(auto_now=True),
        ),
        migrations.RunPython(carry_over_old_rows, migrations.RunPython.noop),
        migrations.RemoveField(
            model_name="address",
            name="location",
        ),
        migrations.AlterField(
            model_name="address",
            name="lat",
            field=models.DecimalField(decimal_places=6, max_digits=9),
        ),
        migrations.AlterField(
            model_name="address",
            name="lng",
            field=models.DecimalField(decimal_places=6, max_digits=9),
        ),
        migrations.RemoveField(
            model_name="user",
            name="username",
        ),
        migrations.AlterField(
            model_name="address",
            name="city",
            field=models.CharField(max_length=100),
        ),
        migrations.AlterField(
            model_name="address",
            name="id",
            field=models.AutoField(
                auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
            ),
        ),
        migrations.AlterField(
            model_name="address",
            name="label",
            field=models.CharField(blank=True, max_length=50, null=True),
        ),
        migrations.AlterField(
            model_name="address",
            name="line1",
            field=models.CharField(max_length=255),
        ),
        migrations.AlterField(
            model_name="address",
            name="user",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="addresses",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AlterField(
            model_name="rider",
            name="license_no",
            field=models.CharField(max_length=50),
        ),
        migrations.AlterField(
            model_name="rider",
            name="vehicle_type",
            field=models.CharField(
                choices=[("bike", "Motorbike"), ("bicycle", "Bicycle"), ("car", "Car")],
                max_length=30,
            ),
        ),
        migrations.AlterField(
            model_name="rider",
            name="verification_status",
            field=models.CharField(
                choices=[
                    ("pending", "Pending"),
                    ("verified", "Verified"),
                    ("rejected", "Rejected"),
                ],
                default="pending",
                max_length=20,
            ),
        ),
        migrations.AlterField(
            model_name="user",
            name="email",
            field=models.EmailField(blank=True, max_length=254, null=True, unique=True),
        ),
        migrations.AlterField(
            model_name="user",
            name="id",
            field=models.AutoField(
                auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
            ),
        ),
        migrations.AlterField(
            model_name="user",
            name="name",
            field=models.CharField(max_length=100),
        ),
        migrations.AlterField(
            model_name="user",
            name="password",
            field=models.CharField(db_column="password_hash", max_length=255),
        ),
        migrations.AlterField(
            model_name="user",
            name="phone",
            field=models.CharField(
                max_length=13,
                unique=True,
                validators=[
                    django.core.validators.RegexValidator(
                        "^\\+923\\d{9}\\Z", "Enter the number as +923XXXXXXXXX."
                    )
                ],
            ),
        ),
        migrations.AlterField(
            model_name="user",
            name="status",
            field=models.CharField(
                choices=[
                    ("active", "Active"),
                    ("blocked", "Blocked"),
                    ("inactive", "Inactive"),
                ],
                default="active",
                max_length=20,
            ),
        ),
        migrations.AlterField(
            model_name="user",
            name="user_type",
            field=models.CharField(
                choices=[
                    ("customer", "Customer"),
                    ("rider", "Rider"),
                    ("staff", "Restaurant staff"),
                    ("admin", "Admin"),
                ],
                max_length=20,
            ),
        ),
        migrations.AddConstraint(
            model_name="rider",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("verification_status__in", ["pending", "verified", "rejected"])
                ),
                name="rider_verification_status_is_defined",
            ),
        ),
        migrations.AddConstraint(
            model_name="user",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("user_type__in", ["customer", "rider", "staff", "admin"])
                ),
                name="user_type_is_defined",
            ),
        ),
        migrations.AddConstraint(
            model_name="user",
            constraint=models.CheckConstraint(
                condition=models.Q(("status__in", ["active", "blocked", "inactive"])),
                name="user_status_is_defined",
            ),
        ),
    ]
