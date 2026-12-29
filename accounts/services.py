"""The actions that create or change accounts, in one place.

Views and forms call these functions instead of writing to the models
themselves. That way every way of creating a rider (the signup page, a
future API endpoint, a test) does exactly the same steps, and the steps
that belong together happen together: each function runs in one database
transaction, so if one step fails, none of them is saved.
"""

from django.db import transaction

from payments.models import Wallet
from restaurants.models import RestaurantStaff

from .models import Address, Rider, Role, User


# ---------- creating accounts ----------

@transaction.atomic
def create_customer(*, name, phone, password, email=None):
    """A customer account, its wallet (balance 0) and the Customer role."""
    user = User.objects.create_user(
        name=name, phone=phone, email=email, user_type=User.UserType.CUSTOMER, password=password,
    )
    Wallet.objects.create(customer=user)
    user.groups.add(Role.objects.get(name=Role.CUSTOMER))
    return user


@transaction.atomic
def create_rider(*, name, phone, password, vehicle_type, license_no, email=None):
    """A rider account and its rider profile.

    The profile starts as "pending": the rider can log in and see their
    dashboard, but can't go online until an admin verifies their licence
    (Django admin > Riders > "Verify the selected riders").
    """
    user = User.objects.create_user(
        name=name, phone=phone, password=password, email=email, user_type=User.UserType.RIDER,
    )
    Rider.objects.create(user=user, vehicle_type=vehicle_type, license_no=license_no)
    user.groups.add(Role.objects.get(name=Role.RIDER))
    return user


@transaction.atomic
def create_staff(*, branch, name, phone, password, email=None):
    """A restaurant staff account that works at `branch`.

    There's no public signup for staff: anyone could claim to work at a
    restaurant and then see its orders. Instead the restaurant's owner adds
    their staff from the "My restaurants" page, which calls this.
    """
    user = User.objects.create_user(
        name=name, phone=phone, password=password, email=email, user_type=User.UserType.STAFF,
    )
    RestaurantStaff.objects.create(user=user, branch=branch)
    user.groups.add(Role.objects.get(name=Role.RESTAURANT_STAFF))
    return user


@transaction.atomic
def remove_staff(staff_row):
    """Take a staff member off a branch.

    The account itself stays (it may have order history), but once the person
    works at no branch any more, they lose the Restaurant staff role, so they
    can't see any restaurant's orders.
    """
    user = staff_row.user
    staff_row.delete()
    if not user.staff_roles.exists():
        user.groups.remove(Role.objects.get(name=Role.RESTAURANT_STAFF))


# ---------- riders ----------

class RiderNotVerified(Exception):
    """A rider tried to go online before an admin verified them."""


def set_rider_online(rider, online):
    """Go online (ready for deliveries) or offline. Only verified riders may go online."""
    if online and rider.verification_status != Rider.VerificationStatus.VERIFIED:
        raise RiderNotVerified('You can go online once your licence is verified.')
    rider.is_online = online
    rider.save(update_fields=['is_online', 'updated_at'])
    return rider


# ---------- addresses ----------

@transaction.atomic
def add_address(*, user, **data):
    """Save a new address. A customer's first address becomes their default."""
    is_first = not user.addresses.exists()
    return Address.objects.create(user=user, is_default=is_first, **data)


@transaction.atomic
def set_default_address(address):
    # The database allows only one default per user (one_default_address_per_user),
    # so the old default is switched off first, in the same transaction.
    address.user.addresses.filter(is_default=True).exclude(pk=address.pk).update(is_default=False)
    address.is_default = True
    address.save(update_fields=['is_default', 'updated_at'])


@transaction.atomic
def delete_address(address):
    """Delete an address. If it was the default, the oldest remaining one becomes the default."""
    was_default = address.is_default
    user = address.user
    address.delete()
    if was_default:
        next_address = user.addresses.order_by('id').first()
        if next_address:
            set_default_address(next_address)
