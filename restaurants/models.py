from django.conf import settings
from django.core.validators import URLValidator
from django.db import models

from core.fields import ShortTextField


class Restaurant(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending approval'
        ACTIVE = 'active', 'Active'
        SUSPENDED = 'suspended', 'Suspended'

    name = ShortTextField()
    logo_url = ShortTextField(null=True, blank=True, validators=[URLValidator()])
    commission_rate = models.DecimalField(max_digits=5, decimal_places=2)
    status = ShortTextField(choices=Status.choices, default=Status.PENDING)

    class Meta:
        db_table = 'restaurants'

    def __str__(self):
        return self.name


class Branch(models.Model):
    restaurant = models.ForeignKey(Restaurant, on_delete=models.CASCADE, related_name='branches')
    address = models.OneToOneField('accounts.Address', on_delete=models.PROTECT, related_name='branch')
    delivery_radius = models.PositiveIntegerField(help_text='In metres')
    # What this branch charges for delivery. The order copies it at checkout.
    delivery_fee = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    is_accepting_orders = models.BooleanField(default=True)
    opens_at = models.TimeField()
    closes_at = models.TimeField()

    class Meta:
        db_table = 'branches'
        verbose_name_plural = 'branches'

    def __str__(self):
        return f'{self.restaurant.name} ({self.address.city})'


class RestaurantStaff(models.Model):
    # The ERD uses (user_id, branch_id) together as the primary key. Django's admin site
    # can't show a table with a two-column primary key, so this table has its own id,
    # and the "one row per user per branch" rule is kept by the constraint below.
    class Role(models.TextChoices):
        OWNER = 'owner', 'Owner'
        MANAGER = 'manager', 'Manager'
        STAFF = 'staff', 'Staff'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='staff_roles')
    branch = models.ForeignKey(Branch, on_delete=models.CASCADE, related_name='staff')
    role = ShortTextField(choices=Role.choices, default=Role.STAFF)

    class Meta:
        db_table = 'restaurant_staff'
        verbose_name_plural = 'restaurant staff'
        constraints = [
            models.UniqueConstraint(fields=['user', 'branch'], name='one_staff_row_per_user_per_branch'),
        ]

    def __str__(self):
        return f'{self.user} ({self.role}) at {self.branch}'


class MenuItem(models.Model):
    branch = models.ForeignKey(Branch, on_delete=models.CASCADE, related_name='menu_items')
    name = ShortTextField()
    description = models.TextField(null=True, blank=True)
    image_url = ShortTextField(null=True, blank=True, validators=[URLValidator()])
    price = models.DecimalField(max_digits=12, decimal_places=2)
    is_available = models.BooleanField(default=True)
    # Soft delete: a removed item keeps its row (old orders still point to it) and gets a date here.
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'menu_items'

    def __str__(self):
        return self.name
