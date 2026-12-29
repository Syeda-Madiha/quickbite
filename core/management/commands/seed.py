"""Fill the database with fake test data.

    python manage.py seed                 # a small amount, good for everyday testing
    python manage.py seed --orders 5000   # choose your own amounts
    python manage.py seed --clear         # delete the old data first (admin accounts stay)

About 2 million rows in total:

    python manage.py seed --clear --customers 100000 --riders 2000 --restaurants 500 --orders 225000 --days 365
"""
import random
import re
from contextlib import contextmanager
from datetime import time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from uuid import uuid4

from django.contrib.auth.hashers import make_password
from django.contrib.gis.geos import Point
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.utils import timezone
from faker import Faker

from accounts.models import Address, Rider, Role, User
from orders.models import Order, OrderItem, OrderStatusHistory
from payments.models import Wallet, WalletTransaction
from restaurants.models import Branch, MenuItem, Restaurant, RestaurantStaff

# Every fake user gets this password, so you can log in as any of them while testing.
# Test data only. Never use it for a real account.
SEED_PASSWORD = 'quickbite-test-123'

# Rows are sent to the database in groups of this size. One row at a time
# would mean millions of separate trips to the database.
BATCH = 5000

# Made-up numbers for test orders. The tables don't say where these come from yet.
DELIVERY_FEE = Decimal('150.00')
TAX_RATE = Decimal('0.05')
RIDER_SHARE = Decimal('0.10')
PLATFORM_SHARE = Decimal('0.20')

# city: (latitude, longitude, areas)
CITIES = {
    'Lahore': (31.5204, 74.3587, ['Gulberg', 'DHA Phase 5', 'Johar Town', 'Model Town', 'Bahria Town']),
    'Karachi': (24.8607, 67.0011, ['Clifton', 'DHA Phase 6', 'Gulshan-e-Iqbal', 'PECHS', 'North Nazimabad']),
    'Islamabad': (33.6844, 73.0479, ['F-7', 'F-10', 'G-11', 'Blue Area', 'Bahria Enclave']),
}
CITY_NAMES = list(CITIES)

RESTAURANT_FIRST = ['Lahori', 'Karachi', 'Royal', 'Desi', 'Spice', 'Butt', 'Savour', 'Tandoori', 'Chai', 'Burger']
RESTAURANT_SECOND = ['Tikka House', 'Biryani Centre', 'Karahi Point', 'Grill', 'Kitchen', 'Foods', 'Dhaba', 'Hub']

# (name, lowest price, highest price)
DISHES = [
    ('Chicken Biryani', 350, 650), ('Beef Biryani', 400, 750), ('Chicken Karahi', 1200, 2200),
    ('Mutton Karahi', 2400, 3800), ('Chicken Tikka', 380, 600), ('Seekh Kabab', 450, 800),
    ('Zinger Burger', 450, 750), ('Beef Burger', 550, 950), ('Club Sandwich', 500, 800),
    ('Chicken Shawarma', 250, 450), ('Daal Makhni', 350, 600), ('Chicken Handi', 1100, 1900),
    ('Nihari', 600, 1100), ('Haleem', 400, 700), ('Garlic Naan', 80, 150), ('Roghni Naan', 60, 120),
    ('Fries', 200, 380), ('Raita', 100, 180), ('Gulab Jamun', 200, 400), ('Kheer', 220, 380),
    ('Soft Drink', 100, 180), ('Mint Margarita', 250, 420), ('Lassi', 200, 350), ('Doodh Patti Chai', 100, 200),
]

DELIVERY_NOTES = [
    'Ring the bell twice', 'Call when you reach the gate', 'Leave it with the guard',
    'Second floor, left door', 'Do not ring, baby is sleeping', 'Extra ketchup please',
]

# status: how often it is picked (out of 100)
STATUSES = ['delivered', 'picked_up', 'assigned', 'accepted', 'placed', 'cancelled', 'rejected']
STATUS_WEIGHTS = [60, 6, 6, 8, 8, 7, 5]
IN_PROGRESS = {'placed', 'accepted', 'assigned', 'picked_up'}
NEEDS_RIDER = {'assigned', 'picked_up', 'delivered'}

# The steps an order goes through to reach each status.
STATUS_PATHS = {
    'placed': ['placed'],
    'accepted': ['placed', 'accepted'],
    'assigned': ['placed', 'accepted', 'assigned'],
    'picked_up': ['placed', 'accepted', 'assigned', 'picked_up'],
    'delivered': ['placed', 'accepted', 'assigned', 'picked_up', 'delivered'],
    'rejected': ['placed', 'rejected'],
    'cancelled': ['placed', 'cancelled'],
}


def money(value):
    return Decimal(value).quantize(Decimal('0.01'), ROUND_HALF_UP)


def chunks(items, size):
    for start in range(0, len(items), size):
        yield items[start:start + size]


@contextmanager
def keep_given_dates(*fields):
    """Let the seed choose dates in the past.

    Columns like placed_at are normally stamped with "now" by Django, whatever value
    you give them. Inside this block that is switched off, then switched back on.
    """
    saved = [(field, field.auto_now, field.auto_now_add) for field in fields]
    for field in fields:
        field.auto_now = field.auto_now_add = False
    try:
        yield
    finally:
        for field, auto_now, auto_now_add in saved:
            field.auto_now, field.auto_now_add = auto_now, auto_now_add


class Command(BaseCommand):
    help = 'Fill the database with fake test data.'

    def add_arguments(self, parser):
        parser.add_argument('--customers', type=int, default=20)
        parser.add_argument('--riders', type=int, default=6)
        parser.add_argument('--restaurants', type=int, default=5)
        parser.add_argument('--orders', type=int, default=60)
        parser.add_argument('--days', type=int, default=30, help='Spread the orders over this many past days.')
        parser.add_argument('--seed', type=int, help='Give the same number to get the same fake data again.')
        parser.add_argument(
            '--clear', action='store_true',
            help='Delete ALL data first, including rows you added by hand. Admin accounts and roles stay.',
        )

    @transaction.atomic  # all or nothing: if anything fails, no half-made data is left behind
    def handle(self, *args, **options):
        if options['seed'] is not None:
            Faker.seed(options['seed'])
            random.seed(options['seed'])
        self.days = options['days']
        # Asking Faker for a new name each time is slow, so make a pool once and pick from it.
        fake = Faker('en_PK')
        self.names = [fake.name() for _ in range(3000)]
        # Hashing a password is slow on purpose. Hash once and reuse it for every fake user.
        self.hashed_password = make_password(SEED_PASSWORD)

        self.admin = User.objects.filter(is_superuser=True).order_by('id').first()
        if self.admin is None:
            raise CommandError('Create an admin first: python manage.py createsuperuser')

        if options['clear']:
            self.clear()
        self.used_phones = set(User.objects.values_list('phone', flat=True))

        self.stdout.write('Making customers, addresses and wallets...')
        customers = self.make_users(options['customers'], User.UserType.CUSTOMER)
        places = self.make_addresses(customers)
        wallets = self.make_wallets(customers)

        self.stdout.write('Making riders, restaurants, branches and menus...')
        riders = self.make_riders(options['riders'])
        self.make_restaurants(options['restaurants'])

        self.stdout.write('Making orders...')
        self.make_orders(options['orders'], customers, places, wallets, riders)

        self.stdout.write(self.style.SUCCESS('Done. The database now has:'))
        total = 0
        for model in [User, Address, Rider, Restaurant, Branch, RestaurantStaff, MenuItem,
                      Order, OrderItem, OrderStatusHistory, Wallet, WalletTransaction]:
            count = model.objects.count()
            total += count
            self.stdout.write(f'  {model._meta.db_table}: {count:,}')
        self.stdout.write(f'  total: {total:,}')

    # ---------- deleting ----------

    def clear(self):
        # TRUNCATE empties whole tables at once. Deleting millions of rows one by one would take very long.
        tables = [
            'wallet_transactions', 'rider_deposits', 'order_status_history', 'order_items', 'orders',
            'payouts', 'wallets', 'menu_items', 'restaurant_staff', 'branches', 'restaurants', 'riders', 'addresses',
        ]
        with connection.cursor() as cursor:
            cursor.execute(f'TRUNCATE {", ".join(tables)} RESTART IDENTITY')
        User.objects.filter(is_superuser=False).delete()
        self.stdout.write('Old data deleted.')

    # ---------- people ----------

    def new_phone(self):
        while True:
            phone = f'+923{random.randrange(10 ** 9):09d}'
            if phone not in self.used_phones:
                self.used_phones.add(phone)
                return phone

    # The role each kind of fake user gets. Restaurant owners are the exception:
    # they're staff users, but make_restaurants gives them the owner role instead.
    ROLE_FOR = {
        User.UserType.CUSTOMER: Role.CUSTOMER,
        User.UserType.RIDER: Role.RIDER,
        User.UserType.STAFF: Role.RESTAURANT_STAFF,
    }

    def make_users(self, count, user_type, role_name=None):
        """Make the users, give each one a role, and return their ids."""
        role = Role.objects.get(name=role_name or self.ROLE_FOR[user_type])
        UserRole = User.groups.through  # the hidden table behind user.groups
        ids = []
        for start in range(0, count, BATCH):
            users = []
            for _ in range(min(BATCH, count - start)):
                phone = self.new_phone()
                name = random.choice(self.names)
                email = None
                if random.random() < 0.7:  # about 3 in 10 users have no email, as in real life
                    # The phone digits make the email unique, because no two users share a phone.
                    slug = re.sub(r'[^a-z]+', '.', name.lower()).strip('.')
                    email = f'{slug}.{phone[-9:]}@example.com'
                users.append(User(
                    phone=phone, name=name, email=email, password=self.hashed_password, user_type=user_type,
                ))
            new_ids = [user.pk for user in User.objects.bulk_create(users)]
            UserRole.objects.bulk_create([UserRole(user_id=user_id, group_id=role.pk) for user_id in new_ids])
            ids += new_ids
        return ids

    def random_place(self, city):
        """A made-up street address with a map point close to the city centre."""
        lat, lng, areas = CITIES[city]
        line1 = f'House {random.randint(1, 400)}, Street {random.randint(1, 40)}, {random.choice(areas)}'
        return line1, round(lat + random.uniform(-0.06, 0.06), 6), round(lng + random.uniform(-0.06, 0.06), 6)

    def make_addresses(self, customers):
        """Give each customer 1 or 2 addresses. Returns {customer id: [(label, line1, city, lat, lng), ...]}."""
        places = {}
        for chunk in chunks(customers, BATCH):
            rows = []
            for customer_id in chunk:
                city = random.choice(CITY_NAMES)
                places[customer_id] = []
                for number, label in enumerate(random.sample(['Home', 'Office', 'Parents'], random.randint(1, 2))):
                    line1, lat, lng = self.random_place(city)
                    places[customer_id].append((label, line1, city, lat, lng))
                    rows.append(Address(
                        user_id=customer_id, label=label, line1=line1, city=city,
                        lat=Decimal(str(lat)), lng=Decimal(str(lng)), is_default=(number == 0),
                    ))
            Address.objects.bulk_create(rows)
        return places

    def make_wallets(self, customers):
        """Give 6 in 10 customers a wallet with a first top-up. Returns {customer id: [wallet id, balance]}."""
        wallets = {}
        long_ago = timezone.now() - timedelta(days=self.days + 15)
        with keep_given_dates(WalletTransaction._meta.get_field('created_at')):
            for chunk in chunks(random.sample(customers, int(len(customers) * 0.6)), BATCH):
                rows = Wallet.objects.bulk_create([
                    Wallet(customer_id=customer_id, balance=money(random.choice([500, 1000, 2000, 3000, 5000])))
                    for customer_id in chunk
                ])
                WalletTransaction.objects.bulk_create([
                    WalletTransaction(
                        wallet_id=wallet.pk, type=WalletTransaction.Type.TOPUP, amount=wallet.balance,
                        balance_after=wallet.balance, idempotency_key=uuid4().hex, created_at=long_ago,
                    )
                    for wallet in rows
                ])
                for wallet in rows:
                    wallets[wallet.customer_id] = [wallet.pk, wallet.balance]
        return wallets

    def make_riders(self, count):
        """Make the riders and return their ids (a rider's id is its user's id)."""
        user_ids = self.make_users(count, User.UserType.RIDER)
        Rider.objects.bulk_create([
            Rider(
                user_id=user_id,
                vehicle_type=random.choices(['bike', 'bicycle', 'car'], weights=[80, 10, 10])[0],
                license_no=f'LHR-{random.randrange(10 ** 8):08d}',
                verification_status=Rider.VerificationStatus.VERIFIED,
                is_online=random.random() < 0.5,
            )
            for user_id in user_ids
        ], batch_size=BATCH)
        return user_ids

    # ---------- restaurants ----------

    def make_restaurants(self, count):
        names = set(Restaurant.objects.values_list('name', flat=True))
        restaurants = []
        # Every restaurant needs an owner, so the owners' accounts are made first.
        owners = self.make_users(count, User.UserType.STAFF, role_name=Role.RESTAURANT_OWNER)
        for owner_id in owners:
            name = f'{random.choice(RESTAURANT_FIRST)} {random.choice(RESTAURANT_SECOND)}'
            while name in names:
                name = f'{random.choice(RESTAURANT_FIRST)} {random.choice(RESTAURANT_SECOND)} {random.randint(2, 9999)}'
            names.add(name)
            restaurants.append(Restaurant(name=name, onboarded_by=self.admin, owner_id=owner_id))
        Restaurant.objects.bulk_create(restaurants, batch_size=BATCH)

        branches, cities = [], []
        for restaurant in restaurants:
            for _ in range(random.randint(1, 2)):
                city = random.choice(CITY_NAMES)
                line1, lat, lng = self.random_place(city)
                cities.append(city)
                branches.append(Branch(
                    restaurant_id=restaurant.pk, address=f'{line1}, {city}',
                    location=Point(lng, lat, srid=4326),  # a map point is (longitude, latitude)
                    delivery_radius=random.choice([3000, 5000, 8000]),
                    opens_at=time(random.choice([9, 10, 11, 12])), closes_at=time(23, 0),
                ))
        Branch.objects.bulk_create(branches, batch_size=BATCH)

        # Remembered for the orders step, so it doesn't have to ask the database again.
        self.branches_by_city = {city: [] for city in CITY_NAMES}
        self.all_branches = []
        self.staff = {}   # {branch id: [user ids]}
        self.menus = {}   # {branch id: [(menu item id, name, price, prep minutes), ...]}

        staff_links, dishes = [], []
        # Each branch has 2 staff. At a restaurant's first branch, one of the two is the
        # owner, so fewer new staff accounts are needed than 2 per branch.
        owner_of = {restaurant.pk: restaurant.owner_id for restaurant in restaurants}
        staff_users = iter(self.make_users(len(branches) * 2 - len(restaurants), User.UserType.STAFF))
        has_owner_at_a_branch = set()
        for branch, city in zip(branches, cities):
            self.branches_by_city[city].append(branch.pk)
            self.all_branches.append(branch.pk)
            if branch.restaurant_id not in has_owner_at_a_branch:
                has_owner_at_a_branch.add(branch.restaurant_id)
                self.staff[branch.pk] = [owner_of[branch.restaurant_id], next(staff_users)]
            else:
                self.staff[branch.pk] = [next(staff_users), next(staff_users)]
            staff_links += [RestaurantStaff(user_id=user_id, branch_id=branch.pk) for user_id in self.staff[branch.pk]]
            for dish, low, high in random.sample(DISHES, random.randint(6, 10)):
                dishes.append(MenuItem(
                    branch_id=branch.pk, name=dish, description=f'Freshly made {dish.lower()}.',
                    price=money(random.randrange(low, high + 1, 10)),
                    prep_minutes=random.choice([10, 15, 20, 25, 30]),
                ))
        RestaurantStaff.objects.bulk_create(staff_links, batch_size=BATCH)
        for item in MenuItem.objects.bulk_create(dishes, batch_size=BATCH):
            self.menus.setdefault(item.branch_id, []).append((item.pk, item.name, item.price, item.prep_minutes))

    # ---------- orders ----------

    def make_orders(self, count, customers, places, wallets, riders):
        if not (customers and self.all_branches):
            return
        now = timezone.now()
        recent = now - timedelta(hours=3)
        # Oldest first, so each wallet's balance goes down in the right order.
        times = sorted(now - timedelta(minutes=random.randint(5, self.days * 24 * 60)) for _ in range(count))
        changed_wallets = set()
        done = 0

        dated = [
            Order._meta.get_field('placed_at'), Order._meta.get_field('updated_at'),
            OrderStatusHistory._meta.get_field('changed_at'), WalletTransaction._meta.get_field('created_at'),
        ]
        with keep_given_dates(*dated):
            for chunk in chunks(times, BATCH):
                orders, details = [], []
                for placed_at in chunk:
                    customer_id = random.choice(customers)
                    label, line1, city, lat, lng = random.choice(places[customer_id])
                    # Prefer a branch in the customer's own city.
                    branch_id = random.choice(self.branches_by_city[city] or self.all_branches)
                    menu = self.menus[branch_id]

                    lines = [(item, random.randint(1, 3)) for item in random.sample(menu, random.randint(1, min(4, len(menu))))]
                    subtotal = sum((item[2] * quantity for item, quantity in lines), Decimal('0'))
                    tax = money(subtotal * TAX_RATE)
                    total = subtotal + DELIVERY_FEE + tax
                    base = subtotal + DELIVERY_FEE
                    rider_earning = money(base * RIDER_SHARE)
                    commission = money(base * PLATFORM_SHARE)

                    status = random.choices(STATUSES, weights=STATUS_WEIGHTS)[0]
                    if status in IN_PROGRESS and placed_at < recent:
                        status = 'delivered'  # an order from last week can't still be on its way
                    if status in NEEDS_RIDER and not riders:
                        status = 'accepted'
                    rider_id = random.choice(riders) if status in NEEDS_RIDER else None
                    stopped = status in ('cancelled', 'rejected')

                    wallet = wallets.get(customer_id)
                    method = random.choices(['cash', 'online_transfer', 'wallet'], weights=[60, 25, 15])[0]
                    if stopped or (method == 'wallet' and (wallet is None or wallet[1] < total)):
                        method = 'cash'

                    # Each step happens a few minutes after the one before it.
                    steps, moment = [], placed_at
                    for step in STATUS_PATHS[status]:
                        steps.append((step, moment))
                        moment += timedelta(minutes=random.randint(3, 15))
                    last_change = steps[-1][1]
                    delivered_at = last_change if status == 'delivered' else None
                    # Cash is paid at the door. Wallet and transfer are paid while ordering.
                    paid_at = delivered_at if method == 'cash' else placed_at

                    payment = None
                    if method == 'wallet':
                        wallet[1] -= total
                        changed_wallets.add(customer_id)
                        payment = (wallet[0], -total, wallet[1])

                    orders.append(Order(
                        customer_id=customer_id, branch_id=branch_id, rider_id=rider_id, status=status,
                        subtotal=subtotal, delivery_fee=DELIVERY_FEE, tax=tax, total=total,
                        rider_earning=rider_earning, commission_amount=commission,
                        restaurant_earning=base - rider_earning - commission,
                        payment_method=method, payment_status='paid' if paid_at else 'pending', paid_at=paid_at,
                        delivery_address={'label': label, 'line1': line1, 'city': city, 'lat': lat, 'lng': lng},
                        estimated_delivery_at=placed_at + timedelta(minutes=max(item[3] for item, _ in lines) + 25),
                        delivered_at=delivered_at,
                        delivery_notes=random.choice(DELIVERY_NOTES) if random.random() < 0.4 else None,
                        placed_at=placed_at, updated_at=last_change,
                    ))
                    details.append((lines, steps, payment))

                # After this line every order has its id, which the rows below need.
                Order.objects.bulk_create(orders)

                items, history, payments = [], [], []
                for order, (lines, steps, payment) in zip(orders, details):
                    for (item_id, name, price, _), quantity in lines:
                        items.append(OrderItem(
                            order_id=order.pk, menu_item_id=item_id, item_name=name, unit_price=price,
                            quantity=quantity, line_total=price * quantity,
                        ))
                    for step, moment in steps:
                        if step in ('placed', 'cancelled'):
                            changed_by = order.customer_id
                        elif step in ('accepted', 'rejected'):
                            changed_by = random.choice(self.staff[order.branch_id])
                        elif step == 'assigned':
                            changed_by = self.admin.pk
                        else:  # picked_up, delivered
                            changed_by = order.rider_id
                        history.append(OrderStatusHistory(
                            order_id=order.pk, status=step, changed_by_id=changed_by, changed_at=moment,
                        ))
                    if payment:
                        wallet_id, amount, balance_after = payment
                        payments.append(WalletTransaction(
                            wallet_id=wallet_id, type=WalletTransaction.Type.ORDER_PAYMENT, amount=amount,
                            balance_after=balance_after, order_id=order.pk, idempotency_key=uuid4().hex,
                            created_at=order.placed_at,
                        ))
                OrderItem.objects.bulk_create(items, batch_size=BATCH)
                OrderStatusHistory.objects.bulk_create(history, batch_size=BATCH)
                WalletTransaction.objects.bulk_create(payments, batch_size=BATCH)

                done += len(orders)
                if count > BATCH:
                    self.stdout.write(f'  {done:,} of {count:,} orders')

        # Save the new balance of every wallet that paid for something.
        Wallet.objects.bulk_update(
            [Wallet(pk=wallets[customer_id][0], balance=wallets[customer_id][1]) for customer_id in changed_wallets],
            ['balance'], batch_size=1000,
        )
