from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, Group, PermissionsMixin
from django.core.validators import RegexValidator
from django.db import models


class UserManager(BaseUserManager):
    def create_user(self, phone, password=None, **extra_fields):
        user = self.model(phone=phone, **extra_fields)
        user.set_password(password)  # stores a hash, never the password itself
        user.save(using=self._db)
        return user

    def create_superuser(self, phone, password=None, **extra_fields):
        # An account made with `createsuperuser` is an admin account.
        extra_fields.setdefault('user_type', 'admin')
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        return self.create_user(phone, password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    # What kind of account this is. One account has exactly one type.
    # (Roles are separate: they say what the account is allowed to do.)
    class UserType(models.TextChoices):
        CUSTOMER = 'customer', 'Customer'
        RIDER = 'rider', 'Rider'
        STAFF = 'staff', 'Restaurant staff'
        ADMIN = 'admin', 'Admin'

    class Status(models.TextChoices):
        ACTIVE = 'active', 'Active'
        BLOCKED = 'blocked', 'Blocked'
        INACTIVE = 'inactive', 'Inactive'

    # Not in the ERD: is_staff, and is_superuser (from PermissionsMixin).
    # Django's admin site needs them.
    is_staff = models.BooleanField(default=False)

    name = models.CharField(max_length=100)
    phone = models.CharField(
        max_length=13, unique=True,
        validators=[RegexValidator(r'^\+923\d{9}\Z', 'Enter the number as +923XXXXXXXXX.')],
    )
    email = models.EmailField(max_length=254, unique=True, null=True, blank=True)
    password = models.CharField(max_length=255, db_column='password_hash')
    user_type = models.CharField(max_length=20, choices=UserType.choices)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    last_login = None  # AbstractBaseUser adds this column; the ERD doesn't have it

    objects = UserManager()

    USERNAME_FIELD = 'phone'
    EMAIL_FIELD = 'email'
    REQUIRED_FIELDS = ['name']

    class Meta:
        db_table = 'users'
        constraints = [
            models.CheckConstraint(
                condition=models.Q(user_type__in=['customer', 'rider', 'staff', 'admin']),
                name='user_type_is_defined',
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=['active', 'blocked', 'inactive']), name='user_status_is_defined'
            ),
        ]

    def __str__(self):
        return f'{self.name} ({self.phone})'

    @property
    def is_active(self):
        # Django asks "is_active?" before it lets anyone log in. The answer comes from status.
        # Django's built-in password reset form filters on an is_active column, so it needs
        # its get_users() overridden if that form is used.
        return self.status == self.Status.ACTIVE

    def save(self, *args, **kwargs):
        # An empty email is stored as NULL, so many users can have no email
        # without breaking the "email is unique" rule.
        self.email = self.email or None
        super().save(*args, **kwargs)


class Address(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='addresses')
    label = models.CharField(max_length=50, null=True, blank=True)
    line1 = models.CharField(max_length=255)
    city = models.CharField(max_length=100)
    lat = models.DecimalField(max_digits=9, decimal_places=6)
    lng = models.DecimalField(max_digits=9, decimal_places=6)
    is_default = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'addresses'
        verbose_name_plural = 'addresses'
        constraints = [
            models.UniqueConstraint(
                fields=['user'], condition=models.Q(is_default=True), name='one_default_address_per_user'
            ),
        ]

    def __str__(self):
        return f'{self.line1}, {self.city}'


class Rider(models.Model):
    class VehicleType(models.TextChoices):
        BIKE = 'bike', 'Motorbike'
        BICYCLE = 'bicycle', 'Bicycle'
        CAR = 'car', 'Car'

    class VerificationStatus(models.TextChoices):
        PENDING = 'pending', 'Pending'
        VERIFIED = 'verified', 'Verified'
        REJECTED = 'rejected', 'Rejected'

    user = models.OneToOneField(User, on_delete=models.CASCADE, primary_key=True, related_name='rider')
    vehicle_type = models.CharField(max_length=30, choices=VehicleType.choices)
    license_no = models.CharField(max_length=50)
    verification_status = models.CharField(
        max_length=20, choices=VerificationStatus.choices, default=VerificationStatus.PENDING
    )
    is_online = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'riders'
        constraints = [
            models.CheckConstraint(
                condition=models.Q(verification_status__in=['pending', 'verified', 'rejected']),
                name='rider_verification_status_is_defined',
            ),
        ]

    def __str__(self):
        return self.user.name


class Role(Group):
    # The role names, written once so code doesn't repeat the strings.
    # Migrations 0004_create_roles and 0005_assign_roles create these rows on every database.
    CUSTOMER = 'Customer'
    RESTAURANT_OWNER = 'Restaurant owner'  # owns a restaurant (Restaurant.owner)
    RESTAURANT_STAFF = 'Restaurant staff'  # works at a branch, but doesn't own the restaurant
    RIDER = 'Rider'
    ADMIN = 'Admin'

    class Meta:
        proxy = True
        verbose_name = 'role'
        verbose_name_plural = 'roles'
