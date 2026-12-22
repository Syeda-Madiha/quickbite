from django.contrib.auth.models import AbstractBaseUser, Group, PermissionsMixin
from django.contrib.auth.models import UserManager as DjangoUserManager
from django.contrib.auth.validators import UnicodeUsernameValidator
from django.contrib.gis.db import models
from django.core.validators import validate_email

from core.fields import ShortTextField


class UserManager(DjangoUserManager):
    def create_superuser(self, username, email=None, password=None, **extra_fields):
        # An account made with `createsuperuser` is an admin account.
        extra_fields.setdefault('user_type', 'admin')
        return super().create_superuser(username, email, password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    # What kind of account this is. One account has exactly one type.
    # (Roles are separate: they say what the account is allowed to do.)
    class UserType(models.TextChoices):
        CUSTOMER = 'customer', 'Customer'
        RIDER = 'rider', 'Rider'
        RESTAURANT_STAFF = 'restaurant_staff', 'Restaurant staff'
        ADMIN = 'admin', 'Admin'

    class Status(models.TextChoices):
        ACTIVE = 'active', 'Active'
        SUSPENDED = 'suspended', 'Suspended'

    # Not in the ERD: username, is_staff, and is_superuser (from PermissionsMixin).
    # Django's login and admin site need them.
    username = ShortTextField(unique=True, validators=[UnicodeUsernameValidator()])
    is_staff = models.BooleanField(default=False)

    name = ShortTextField()
    phone = ShortTextField(unique=True)
    email = ShortTextField(unique=True, null=True, blank=True, validators=[validate_email])
    password = ShortTextField(db_column='password_hash')
    user_type = ShortTextField(choices=UserType.choices, default=UserType.CUSTOMER)
    status = ShortTextField(choices=Status.choices, default=Status.ACTIVE)
    created_at = models.DateTimeField(auto_now_add=True)
    last_login = None  # AbstractBaseUser adds this column; the ERD doesn't have it

    objects = UserManager()

    USERNAME_FIELD = 'username'
    EMAIL_FIELD = 'email'
    REQUIRED_FIELDS = ['name', 'phone']

    class Meta:
        db_table = 'users'

    def __str__(self):
        return self.username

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
    # Empty for a restaurant branch's address, which belongs to no user.
    user = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True, related_name='addresses')
    label = ShortTextField(null=True, blank=True)
    line1 = ShortTextField()
    city = ShortTextField()
    location = models.PointField(geography=True)
    is_default = models.BooleanField(default=False)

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
    vehicle_type = ShortTextField(choices=VehicleType.choices)
    license_no = ShortTextField()
    verification_status = ShortTextField(choices=VerificationStatus.choices, default=VerificationStatus.PENDING)
    is_online = models.BooleanField(default=False)

    class Meta:
        db_table = 'riders'

    def __str__(self):
        return self.user.name or self.user.username


class Role(Group):
    class Meta:
        proxy = True
        verbose_name = 'role'
        verbose_name_plural = 'roles'
