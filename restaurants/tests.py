"""Tests for restaurant ownership.

Run them with:  python manage.py test restaurants
"""

from io import StringIO

from django.core.management import call_command
from django.db import IntegrityError
from django.db.models import ProtectedError
from django.test import TestCase

from accounts.models import Role, User

from .models import Restaurant, RestaurantStaff


class RestaurantOwnerTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_superuser('+923000000001', 'Admin-pass-2026!', name='Admin')
        cls.owner = User.objects.create_user('+923000000002', 'Owner-pass-2026!', name='Bilal Owner', user_type='staff')

    def test_a_restaurant_must_have_an_owner(self):
        with self.assertRaises(IntegrityError):
            Restaurant.objects.create(name='No Owner Karahi', onboarded_by=self.admin, owner=None)

    def test_one_person_can_own_several_restaurants(self):
        Restaurant.objects.create(name='Bilal Biryani', onboarded_by=self.admin, owner=self.owner)
        Restaurant.objects.create(name='Bilal Burgers', onboarded_by=self.admin, owner=self.owner)

        self.assertCountEqual(
            self.owner.owned_restaurants.values_list('name', flat=True),
            ['Bilal Biryani', 'Bilal Burgers'],
        )

    def test_an_owner_cannot_be_deleted_while_they_own_a_restaurant(self):
        # on_delete=PROTECT: deleting the owner would leave the restaurant with nobody
        # in charge, so Django refuses. Change the owner first, then delete the user.
        Restaurant.objects.create(name='Bilal Biryani', onboarded_by=self.admin, owner=self.owner)

        with self.assertRaises(ProtectedError):
            self.owner.delete()


class SeedOwnerTests(TestCase):
    def test_seed_gives_every_restaurant_an_owner_who_works_there(self):
        User.objects.create_superuser('+923000000001', 'Admin-pass-2026!', name='Admin')

        call_command(
            'seed', customers=3, riders=2, restaurants=4, orders=5, days=2, seed=1,
            stdout=StringIO(),  # keeps the command's progress messages out of the test output
        )

        self.assertEqual(Restaurant.objects.count(), 4)
        for restaurant in Restaurant.objects.select_related('owner'):
            with self.subTest(restaurant=restaurant.name):
                self.assertEqual(restaurant.owner.user_type, User.UserType.STAFF)
                # The owner is also on the staff of one of the restaurant's own branches.
                self.assertTrue(
                    RestaurantStaff.objects.filter(user=restaurant.owner, branch__restaurant=restaurant).exists()
                )
        # Still 2 staff per branch, as before owners existed.
        self.assertEqual(
            RestaurantStaff.objects.count(),
            2 * sum(restaurant.branches.count() for restaurant in Restaurant.objects.all()),
        )

    def test_seed_gives_every_fake_user_exactly_one_matching_role(self):
        User.objects.create_superuser('+923000000001', 'Admin-pass-2026!', name='Admin')

        call_command('seed', customers=3, riders=2, restaurants=4, orders=5, days=2, seed=1, stdout=StringIO())

        owner_ids = set(Restaurant.objects.values_list('owner_id', flat=True))
        for user in User.objects.filter(is_superuser=False).prefetch_related('groups'):
            with self.subTest(user=user.phone, user_type=user.user_type):
                if user.user_type == User.UserType.STAFF:
                    expected = Role.RESTAURANT_OWNER if user.pk in owner_ids else Role.RESTAURANT_STAFF
                else:
                    expected = {User.UserType.CUSTOMER: Role.CUSTOMER, User.UserType.RIDER: Role.RIDER}[user.user_type]
                self.assertEqual([group.name for group in user.groups.all()], [expected])
