"""Tests for what each role is allowed to do (model-level permissions).

Run them with:  python manage.py test accounts
"""

from django.contrib.auth.models import Permission
from django.test import TestCase

from .models import Role, User
from .roles import ROLE_PERMISSIONS, sync_role_permissions


def make_user(phone, role_name, user_type):
    user = User.objects.create_user(phone, 'Test-pass-2026!', name=role_name, user_type=user_type)
    user.groups.add(Role.objects.get(name=role_name))
    # Fetch again: Django caches a user's permissions the first time it checks them.
    return User.objects.get(pk=user.pk)


class RolePermissionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.customer = make_user('+923000000001', Role.CUSTOMER, 'customer')
        cls.owner = make_user('+923000000002', Role.RESTAURANT_OWNER, 'staff')
        cls.staff = make_user('+923000000003', Role.RESTAURANT_STAFF, 'staff')
        cls.rider = make_user('+923000000004', Role.RIDER, 'rider')
        cls.admin = make_user('+923000000005', Role.ADMIN, 'admin')

    def check(self, user, allowed, refused):
        for perm in allowed:
            with self.subTest(user=user.name, perm=perm, expected='allowed'):
                self.assertTrue(user.has_perm(perm))
        for perm in refused:
            with self.subTest(user=user.name, perm=perm, expected='refused'):
                self.assertFalse(user.has_perm(perm))

    def test_customer(self):
        self.check(
            self.customer,
            allowed=['restaurants.view_menuitem', 'orders.add_order', 'accounts.change_address', 'payments.view_wallet'],
            refused=['restaurants.change_menuitem', 'orders.change_order', 'payments.change_wallet', 'accounts.view_user'],
        )

    def test_restaurant_owner(self):
        self.check(
            self.owner,
            allowed=['restaurants.change_restaurant', 'restaurants.add_menuitem', 'restaurants.delete_menuitem',
                     'restaurants.add_restaurantstaff', 'orders.change_order', 'payments.view_payout'],
            refused=['restaurants.delete_restaurant', 'restaurants.add_restaurant', 'orders.delete_order',
                     'payments.change_payout'],
        )

    def test_restaurant_staff(self):
        self.check(
            self.staff,
            allowed=['restaurants.view_menuitem', 'orders.change_order', 'orders.add_orderstatushistory'],
            refused=['restaurants.change_menuitem', 'restaurants.add_restaurantstaff', 'payments.view_payout'],
        )

    def test_rider(self):
        self.check(
            self.rider,
            allowed=['orders.change_order', 'accounts.change_rider', 'payments.view_riderdeposit'],
            refused=['restaurants.view_menuitem', 'orders.add_order', 'payments.change_riderdeposit'],
        )

    def test_admin_has_every_project_permission(self):
        self.check(
            self.admin,
            allowed=['restaurants.delete_restaurant', 'orders.delete_order', 'payments.change_payout',
                     'accounts.change_user', 'accounts.change_role'],
            refused=[],
        )

    def test_admin_does_not_get_permissions_of_deleted_models(self):
        admin_role = Role.objects.get(name=Role.ADMIN)
        for permission in admin_role.permissions.select_related('content_type'):
            with self.subTest(perm=permission.codename):
                self.assertIsNotNone(permission.content_type.model_class())

    def test_every_role_has_permissions(self):
        for role in Role.objects.all():
            with self.subTest(role=role.name):
                self.assertTrue(role.permissions.exists())

    def test_sync_puts_a_role_back_to_what_roles_py_says(self):
        customer_role = Role.objects.get(name=Role.CUSTOMER)
        # Someone ticks an extra box in the admin...
        customer_role.permissions.add(Permission.objects.get(codename='delete_restaurant'))

        sync_role_permissions()  # ...and the next migrate runs this.

        names = {f'{p.content_type.app_label}.{p.codename}' for p in customer_role.permissions.all()}
        self.assertEqual(names, set(ROLE_PERMISSIONS[Role.CUSTOMER]))
