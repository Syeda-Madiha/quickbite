"""Tests for object-level permissions (core/ownership.py and core/backends.py).

Run them with:  python manage.py test core

The setup builds a tiny world with two restaurants, A and B:

    Restaurant A  (owner: Amna)   branch A  staff: Amna, Sara    menu: Biryani A
    Restaurant B  (owner: Bilal)  branch B  staff: Bilal         menu: Burger B

    Order 1: customer Kamran, from branch A, rider Rizwan
    Order 2: customer Hina,   from branch B, no rider yet
"""

from datetime import date
from decimal import Decimal

from django.contrib.gis.geos import Point
from django.test import TestCase

from accounts.models import Address, Rider, Role, User
from orders.models import Order, OrderItem
from payments.models import Payout
from restaurants.models import Branch, MenuItem, Restaurant, RestaurantStaff

from .ownership import only_allowed

PASSWORD = 'Test-pass-2026!'


def make_user(phone, name, user_type, role_name=None):
    user = User.objects.create_user(phone, PASSWORD, name=name, user_type=user_type)
    if role_name:
        user.groups.add(Role.objects.get(name=role_name))
    return user


def fresh(user):
    """The same user loaded again. Django remembers permissions on the user object
    after the first check, so each test starts from a fresh copy."""
    return User.objects.get(pk=user.pk)


class OwnershipTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.superuser = User.objects.create_superuser('+923000000000', PASSWORD, name='Super')
        cls.admin = make_user('+923000000009', 'Admin', 'admin', Role.ADMIN)
        cls.amna = make_user('+923000000001', 'Amna', 'staff', Role.RESTAURANT_OWNER)
        cls.bilal = make_user('+923000000002', 'Bilal', 'staff', Role.RESTAURANT_OWNER)
        cls.sara = make_user('+923000000003', 'Sara', 'staff', Role.RESTAURANT_STAFF)
        cls.kamran = make_user('+923000000004', 'Kamran', 'customer', Role.CUSTOMER)
        cls.hina = make_user('+923000000005', 'Hina', 'customer', Role.CUSTOMER)
        cls.rizwan = make_user('+923000000006', 'Rizwan', 'rider', Role.RIDER)
        cls.other_rider = make_user('+923000000007', 'Other Rider', 'rider', Role.RIDER)
        cls.no_role = make_user('+923000000008', 'No Role', 'customer')

        cls.rizwan_rider = Rider.objects.create(user=cls.rizwan, vehicle_type='bike', license_no='LHR-1')
        Rider.objects.create(user=cls.other_rider, vehicle_type='bike', license_no='LHR-2')

        cls.restaurant_a = Restaurant.objects.create(name='A', onboarded_by=cls.superuser, owner=cls.amna)
        cls.restaurant_b = Restaurant.objects.create(name='B', onboarded_by=cls.superuser, owner=cls.bilal)
        branch_fields = dict(location=Point(74.35, 31.52, srid=4326), delivery_radius=5000,
                             opens_at='10:00', closes_at='23:00')
        cls.branch_a = Branch.objects.create(restaurant=cls.restaurant_a, address='Gulberg', **branch_fields)
        cls.branch_b = Branch.objects.create(restaurant=cls.restaurant_b, address='DHA', **branch_fields)
        cls.staff_row_sara = RestaurantStaff.objects.create(user=cls.sara, branch=cls.branch_a)
        RestaurantStaff.objects.create(user=cls.amna, branch=cls.branch_a)
        cls.staff_row_bilal = RestaurantStaff.objects.create(user=cls.bilal, branch=cls.branch_b)

        cls.item_a = MenuItem.objects.create(branch=cls.branch_a, name='Biryani A', price=Decimal('500'))
        cls.item_b = MenuItem.objects.create(branch=cls.branch_b, name='Burger B', price=Decimal('700'))

        money = {field: Decimal('100') for field in [
            'subtotal', 'delivery_fee', 'tax', 'total', 'rider_earning', 'commission_amount', 'restaurant_earning']}
        cls.order_1 = Order.objects.create(customer=cls.kamran, branch=cls.branch_a, rider=cls.rizwan_rider,
                                           payment_method='cash', delivery_address={'line1': 'x'}, **money)
        cls.order_2 = Order.objects.create(customer=cls.hina, branch=cls.branch_b,
                                           payment_method='cash', delivery_address={'line1': 'y'}, **money)
        cls.order_1_item = OrderItem.objects.create(order=cls.order_1, menu_item=cls.item_a, item_name='Biryani A',
                                                    unit_price=Decimal('500'), line_total=Decimal('500'))

        cls.kamran_address = Address.objects.create(user=cls.kamran, line1='House 1', city='Lahore',
                                                    lat=Decimal('31.5'), lng=Decimal('74.3'))
        payout_fields = dict(period_start=date(2026, 12, 1), period_end=date(2026, 12, 7),
                             earned_amount=Decimal('1000'), net_amount=Decimal('1000'))
        cls.payout_a = Payout.objects.create(restaurant=cls.restaurant_a, **payout_fields)
        cls.payout_rizwan = Payout.objects.create(rider=cls.rizwan_rider, **payout_fields)

    # ---------- restaurants and menus ----------

    def test_owner_can_change_only_their_own_menu_items(self):
        amna = fresh(self.amna)
        self.assertTrue(amna.has_perm('restaurants.change_menuitem', self.item_a))
        self.assertFalse(amna.has_perm('restaurants.change_menuitem', self.item_b))
        self.assertTrue(amna.has_perm('restaurants.delete_menuitem', self.item_a))
        self.assertFalse(amna.has_perm('restaurants.delete_menuitem', self.item_b))

    def test_owner_can_change_only_their_own_restaurant_and_branches(self):
        amna = fresh(self.amna)
        self.assertTrue(amna.has_perm('restaurants.change_restaurant', self.restaurant_a))
        self.assertFalse(amna.has_perm('restaurants.change_restaurant', self.restaurant_b))
        self.assertTrue(amna.has_perm('restaurants.change_branch', self.branch_a))
        self.assertFalse(amna.has_perm('restaurants.change_branch', self.branch_b))

    def test_owner_manages_only_their_own_staff(self):
        amna = fresh(self.amna)
        self.assertTrue(amna.has_perm('restaurants.delete_restaurantstaff', self.staff_row_sara))
        self.assertFalse(amna.has_perm('restaurants.delete_restaurantstaff', self.staff_row_bilal))

    def test_staff_cannot_change_the_menu_even_at_their_own_branch(self):
        # Blocked by the role (no change_menuitem in accounts/roles.py), not by ownership.
        self.assertFalse(fresh(self.sara).has_perm('restaurants.change_menuitem', self.item_a))

    def test_everyone_with_the_role_can_view_any_menu(self):
        for user in [self.kamran, self.sara, self.amna]:
            with self.subTest(user=user.name):
                self.assertTrue(fresh(user).has_perm('restaurants.view_menuitem', self.item_b))
        self.assertEqual(only_allowed(MenuItem.objects.all(), fresh(self.kamran)).count(), 2)

    def test_editable_menu_list_has_only_the_owners_items(self):
        items = only_allowed(MenuItem.objects.all(), fresh(self.amna), 'change')
        self.assertQuerySetEqual(items, [self.item_a])

    # ---------- orders ----------

    def test_customer_sees_only_their_own_orders(self):
        kamran = fresh(self.kamran)
        self.assertTrue(kamran.has_perm('orders.view_order', self.order_1))
        self.assertFalse(kamran.has_perm('orders.view_order', self.order_2))
        self.assertQuerySetEqual(only_allowed(Order.objects.all(), kamran), [self.order_1])

    def test_customer_cannot_change_even_their_own_order(self):
        self.assertFalse(fresh(self.kamran).has_perm('orders.change_order', self.order_1))

    def test_restaurant_staff_and_owner_see_only_their_branchs_orders(self):
        for user in [self.sara, self.amna]:
            with self.subTest(user=user.name):
                user = fresh(user)
                self.assertTrue(user.has_perm('orders.change_order', self.order_1))
                self.assertFalse(user.has_perm('orders.change_order', self.order_2))
                self.assertQuerySetEqual(only_allowed(Order.objects.all(), user), [self.order_1])

    def test_rider_sees_only_orders_assigned_to_them(self):
        rizwan, other = fresh(self.rizwan), fresh(self.other_rider)
        self.assertTrue(rizwan.has_perm('orders.change_order', self.order_1))
        self.assertFalse(rizwan.has_perm('orders.change_order', self.order_2))
        self.assertFalse(other.has_perm('orders.view_order', self.order_1))
        self.assertQuerySetEqual(only_allowed(Order.objects.all(), other), [])

    def test_order_items_follow_their_order(self):
        self.assertTrue(fresh(self.kamran).has_perm('orders.view_orderitem', self.order_1_item))
        self.assertFalse(fresh(self.hina).has_perm('orders.view_orderitem', self.order_1_item))

    def test_order_list_has_no_duplicates_when_a_branch_has_several_staff(self):
        # Branch A has two staff rows (Amna and Sara). A plain filter would list order 1 twice.
        self.assertEqual(only_allowed(Order.objects.all(), fresh(self.amna)).count(), 1)

    # ---------- personal things ----------

    def test_addresses_are_private(self):
        self.assertTrue(fresh(self.kamran).has_perm('accounts.change_address', self.kamran_address))
        self.assertFalse(fresh(self.hina).has_perm('accounts.view_address', self.kamran_address))

    def test_payouts_are_seen_only_by_whom_they_are_for(self):
        self.assertTrue(fresh(self.amna).has_perm('payments.view_payout', self.payout_a))
        self.assertFalse(fresh(self.bilal).has_perm('payments.view_payout', self.payout_a))
        self.assertTrue(fresh(self.rizwan).has_perm('payments.view_payout', self.payout_rizwan))
        self.assertFalse(fresh(self.other_rider).has_perm('payments.view_payout', self.payout_rizwan))
        self.assertFalse(fresh(self.amna).has_perm('payments.view_payout', self.payout_rizwan))

    # ---------- admins, and people with no role ----------

    def test_admin_role_and_superuser_can_do_everything(self):
        for user in [self.admin, self.superuser]:
            with self.subTest(user=user.name):
                user = fresh(user)
                self.assertTrue(user.has_perm('restaurants.change_menuitem', self.item_b))
                self.assertTrue(user.has_perm('orders.delete_order', self.order_2))
                self.assertEqual(only_allowed(Order.objects.all(), user).count(), 2)

    def test_user_with_no_role_gets_nothing(self):
        user = fresh(self.no_role)
        self.assertFalse(user.has_perm('restaurants.view_menuitem', self.item_a))
        self.assertEqual(only_allowed(MenuItem.objects.all(), user).count(), 0)

    def test_blocked_user_gets_nothing(self):
        self.kamran.status = User.Status.BLOCKED
        self.kamran.save()
        self.assertFalse(fresh(self.kamran).has_perm('orders.view_order', self.order_1))
        self.assertEqual(only_allowed(Order.objects.all(), fresh(self.kamran)).count(), 0)

    def test_a_permission_for_another_model_is_refused(self):
        # "add_menuitem" asked about a Branch isn't a question this backend answers.
        self.assertFalse(fresh(self.amna).has_perm('restaurants.add_menuitem', self.branch_a))
