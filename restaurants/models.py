
from django.conf import settings
from django.contrib.gis.db import models
from django.utils import timezone


class Restaurant(models.Model):
    class Status(models.TextChoices):
        ACTIVE = 'active', 'Active'
        INACTIVE = 'inactive', 'Inactive'

    name = models.CharField(max_length=150)
    logo_url = models.URLField(max_length=2048, null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    # The admin who added the restaurant. Restaurants can't sign up by themselves.
    onboarded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='onboarded_restaurants',
        db_column='onboarded_by',  # the ERD names this column onboarded_by, not onboarded_by_id
    )
    # The person who owns the restaurant and manages it and all its branches.
    # Added in Phase 5 (not in the first ERD) so permissions can ask "is this YOUR restaurant?".
    # One person may own several restaurants (a chain), so this is a ForeignKey, not one-to-one.
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='owned_restaurants',
        # In the admin's user picker, only restaurant staff accounts are offered.
        limit_choices_to={'user_type': 'staff'},
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'restaurants'
        constraints = [
            models.CheckConstraint(
                condition=models.Q(status__in=['active', 'inactive']), name='restaurant_status_is_defined'
            ),
        ]

    def __str__(self):
        return self.name


class Branch(models.Model):
    restaurant = models.ForeignKey(Restaurant, on_delete=models.CASCADE, related_name='branches')
    address = models.CharField(max_length=255)
    location = models.PointField(geography=True)
    delivery_radius = models.PositiveIntegerField(help_text='In metres')
    is_accepting_orders = models.BooleanField(default=True)
    opens_at = models.TimeField()
    closes_at = models.TimeField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'branches'
        verbose_name_plural = 'branches'

    def __str__(self):
        return f'{self.restaurant.name} ({self.address})'

    @property
    def is_open(self):
        now = timezone.localtime().time()
        if self.opens_at <= self.closes_at:
            in_hours = self.opens_at <= now < self.closes_at
        else:  # closes after midnight, e.g. 18:00 to 02:00
            in_hours = now >= self.opens_at or now < self.closes_at
        return self.is_accepting_orders and in_hours


class RestaurantStaff(models.Model):
    # The ERD uses (user_id, branch_id) together as the primary key. Django's admin site
    # can't show a table with a two-column primary key, so this table has its own id,
    # and the "one row per user per branch" rule is kept by the constraint below.
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='staff_roles')
    branch = models.ForeignKey(Branch, on_delete=models.CASCADE, related_name='staff')

    class Meta:
        db_table = 'restaurant_staff'
        verbose_name_plural = 'restaurant staff'
        constraints = [
            models.UniqueConstraint(fields=['user', 'branch'], name='one_staff_row_per_user_per_branch'),
        ]

    def __str__(self):
        return f'{self.user} at {self.branch}'


class MenuItem(models.Model):
    branch = models.ForeignKey(Branch, on_delete=models.CASCADE, related_name='menu_items')
    name = models.CharField(max_length=150)
    description = models.CharField(max_length=1000, null=True, blank=True)
    image_url = models.URLField(max_length=2048, null=True, blank=True)
    price = models.DecimalField(max_digits=12, decimal_places=2)
    prep_minutes = models.PositiveIntegerField(default=15, help_text='Time to prepare this item')
    is_available = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    # Soft delete: a removed item keeps its row (old orders still point to it) and gets a date here.
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'menu_items'

    def __str__(self):
        return self.name
