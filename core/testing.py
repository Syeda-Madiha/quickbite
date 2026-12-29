"""A tiny, fixed set of test data shared by the permission and page tests.

    Restaurant A  (owner: Amna)   branch A  staff: Amna, Sara    menu: Biryani A
    Restaurant B  (owner: Bilal)  branch B  staff: Bilal         menu: Burger B

    Order 1: customer Kamran, from branch A, rider Rizwan
    Order 2: customer Hina,   from branch B, no rider yet

Use it in a TestCase like this:

    @classmethod
    def setUpTestData(cls):
        build_world(cls)      # then use self.amna, self.item_a, self.order_1, ...
"""

from datetime import date
from decimal import Decimal

from django.contrib.gis.geos import Point

from accounts.models import Address, Rider, Role, User
from orders.models import Order, OrderItem
from payments.models import Payout
from restaurants.models import Branch, MenuItem, Restaurant, RestaurantStaff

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


def build_world(world):
    """Create the test data and attach each object to `world` (usually the TestCase class)."""
    world.superuser = User.objects.create_superuser('+923000000000', PASSWORD, name='Super')
    world.admin = make_user('+923000000009', 'Admin', 'admin', Role.ADMIN)
    world.amna = make_user('+923000000001', 'Amna', 'staff', Role.RESTAURANT_OWNER)
    world.bilal = make_user('+923000000002', 'Bilal', 'staff', Role.RESTAURANT_OWNER)
    world.sara = make_user('+923000000003', 'Sara', 'staff', Role.RESTAURANT_STAFF)
    world.kamran = make_user('+923000000004', 'Kamran', 'customer', Role.CUSTOMER)
    world.hina = make_user('+923000000005', 'Hina', 'customer', Role.CUSTOMER)
    world.rizwan = make_user('+923000000006', 'Rizwan', 'rider', Role.RIDER)
    world.other_rider = make_user('+923000000007', 'Other Rider', 'rider', Role.RIDER)
    world.no_role = make_user('+923000000008', 'No Role', 'customer')

    world.rizwan_rider = Rider.objects.create(user=world.rizwan, vehicle_type='bike', license_no='LHR-1')
    Rider.objects.create(user=world.other_rider, vehicle_type='bike', license_no='LHR-2')

    world.restaurant_a = Restaurant.objects.create(name='A', onboarded_by=world.superuser, owner=world.amna)
    world.restaurant_b = Restaurant.objects.create(name='B', onboarded_by=world.superuser, owner=world.bilal)
    branch_fields = dict(location=Point(74.35, 31.52, srid=4326), delivery_radius=5000,
                         opens_at='10:00', closes_at='23:00')
    world.branch_a = Branch.objects.create(restaurant=world.restaurant_a, address='Gulberg', **branch_fields)
    world.branch_b = Branch.objects.create(restaurant=world.restaurant_b, address='DHA', **branch_fields)
    world.staff_row_sara = RestaurantStaff.objects.create(user=world.sara, branch=world.branch_a)
    RestaurantStaff.objects.create(user=world.amna, branch=world.branch_a)
    world.staff_row_bilal = RestaurantStaff.objects.create(user=world.bilal, branch=world.branch_b)

    world.item_a = MenuItem.objects.create(branch=world.branch_a, name='Biryani A', price=Decimal('500'))
    world.item_b = MenuItem.objects.create(branch=world.branch_b, name='Burger B', price=Decimal('700'))

    money = {field: Decimal('100') for field in [
        'subtotal', 'delivery_fee', 'tax', 'total', 'rider_earning', 'commission_amount', 'restaurant_earning']}
    world.order_1 = Order.objects.create(customer=world.kamran, branch=world.branch_a, rider=world.rizwan_rider,
                                       payment_method='cash', delivery_address={'line1': 'x'}, **money)
    world.order_2 = Order.objects.create(customer=world.hina, branch=world.branch_b,
                                       payment_method='cash', delivery_address={'line1': 'y'}, **money)
    world.order_1_item = OrderItem.objects.create(order=world.order_1, menu_item=world.item_a, item_name='Biryani A',
                                                unit_price=Decimal('500'), line_total=Decimal('500'))

    world.kamran_address = Address.objects.create(user=world.kamran, line1='House 1', city='Lahore',
                                                lat=Decimal('31.5'), lng=Decimal('74.3'))
    payout_fields = dict(period_start=date(2026, 12, 1), period_end=date(2026, 12, 7),
                         earned_amount=Decimal('1000'), net_amount=Decimal('1000'))
    world.payout_a = Payout.objects.create(restaurant=world.restaurant_a, **payout_fields)
    world.payout_rizwan = Payout.objects.create(rider=world.rizwan_rider, **payout_fields)
