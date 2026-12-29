from django.db import transaction
from payments.models import Wallet
from .models import User, Rider, Address, Role


@transaction.atomic
def create_customer(*, name, phone, password, email=None):
    user = User.objects.create_user(name=name, phone=phone, email=email, user_type=User.UserType.CUSTOMER, password=password)
    Wallet.objects.create(customer=user)
    user.groups.add(Role.objects.get(name=Role.CUSTOMER))
    return user

@transaction.atomic
def create_rider(*, name, phone, password, vehicle_type, license_no, email=None):
    user = User.objects.create_user(name=name, phone=phone, password=password, email=email, user_type=User.UserType.RIDER)
    Rider.objects.create(user=user, vehicle_type=vehicle_type, license_no=license_no)
    user.groups.add(Role.objects.get(name=Role.RIDER))
    return user

@transaction.atomic
def add_address(*, user, **data):
    is_first = not user.addresses.exists()
    return Address.objects.create(user=user, is_default=is_first, **data)

@transaction.atomic
def set_default_address(address):
    address.user.addresses.filter(is_default=True).update(is_default=False)
    address.is_default = True
    address.save()

@transaction.atomic
def delete_address(address):
    is_default_address = address.is_default
    user = address.user
    address.delete()
    next_address = user.addresses.first()
    if is_default_address:
        if next_address:
            set_default_address(next_address)