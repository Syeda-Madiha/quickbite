"""Tests for owners managing their staff, and for browsing restaurants and menus.

Run them with:  python manage.py test restaurants
"""

from decimal import Decimal

from django.contrib.gis.geos import Point
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import Address, Role, User
from core.testing import build_world, fresh

from .models import Branch, MenuItem, Restaurant, RestaurantStaff

NEW_PASSWORD = 'Karahi-2026!'


class StaffTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        build_world(cls)

    def setUp(self):
        self.add_url = reverse('restaurants:add_staff', args=[self.branch_a.pk])
        self.data = {
            'name': 'Nadia', 'phone': '+923331112233', 'email': '',
            'password1': NEW_PASSWORD, 'password2': NEW_PASSWORD,
        }

    def test_owner_sees_their_staff_and_the_add_link(self):
        self.client.force_login(self.amna)
        response = self.client.get(reverse('restaurants:mine'))
        self.assertContains(response, 'Sara')
        self.assertContains(response, self.add_url)

    def test_owner_adds_a_staff_member_to_their_branch(self):
        self.client.force_login(self.amna)
        response = self.client.post(self.add_url, self.data, follow=True)

        self.assertContains(response, 'Added Nadia.')
        nadia = User.objects.get(phone='+923331112233')
        self.assertEqual(nadia.user_type, User.UserType.STAFF)
        self.assertEqual(list(nadia.groups.values_list('name', flat=True)), [Role.RESTAURANT_STAFF])
        self.assertTrue(RestaurantStaff.objects.filter(user=nadia, branch=self.branch_a).exists())
        # The new staff member can log in with the password the owner chose...
        self.client.logout()
        self.assertTrue(self.client.login(phone='+923331112233', password=NEW_PASSWORD))
        # ...and sees branch A's orders, not branch B's.
        home = self.client.get(reverse('home'))
        self.assertTemplateUsed(home, 'staff/home.html')
        self.assertContains(home, reverse('orders:detail', args=[self.order_1.pk]))
        self.assertNotContains(home, reverse('orders:detail', args=[self.order_2.pk]))

    def test_owner_cannot_add_staff_to_someone_elses_branch(self):
        self.client.force_login(self.bilal)
        self.assertEqual(self.client.get(self.add_url).status_code, 404)
        self.assertEqual(self.client.post(self.add_url, self.data).status_code, 404)
        self.assertFalse(User.objects.filter(phone='+923331112233').exists())

    def test_staff_and_customers_cannot_add_staff(self):
        for user in (self.sara, self.kamran, self.rizwan):
            self.client.force_login(user)
            self.assertEqual(self.client.get(self.add_url).status_code, 403, user.name)

    def test_a_taken_phone_is_rejected(self):
        self.client.force_login(self.amna)
        response = self.client.post(self.add_url, {**self.data, 'phone': self.kamran.phone})
        self.assertContains(response, 'already exists')

    def test_owner_removes_a_staff_member_who_then_loses_access(self):
        self.client.force_login(self.amna)
        response = self.client.post(reverse('restaurants:remove_staff', args=[self.staff_row_sara.pk]), follow=True)

        self.assertContains(response, 'Sara no longer works at Gulberg.')
        self.assertFalse(RestaurantStaff.objects.filter(pk=self.staff_row_sara.pk).exists())
        self.assertNotIn(Role.RESTAURANT_STAFF, fresh(self.sara).groups.values_list('name', flat=True))
        self.client.force_login(self.sara)
        self.assertEqual(self.client.get(reverse('orders:list')).status_code, 403)

    def test_staff_at_two_branches_keeps_the_role_after_leaving_one(self):
        second = RestaurantStaff.objects.create(user=self.sara, branch=self.branch_b)
        self.client.force_login(self.amna)
        self.client.post(reverse('restaurants:remove_staff', args=[self.staff_row_sara.pk]))
        self.assertIn(Role.RESTAURANT_STAFF, fresh(self.sara).groups.values_list('name', flat=True))
        self.assertTrue(RestaurantStaff.objects.filter(pk=second.pk).exists())

    def test_owner_cannot_remove_someone_elses_staff(self):
        self.client.force_login(self.bilal)
        response = self.client.post(reverse('restaurants:remove_staff', args=[self.staff_row_sara.pk]))
        self.assertEqual(response.status_code, 404)
        self.assertTrue(RestaurantStaff.objects.filter(pk=self.staff_row_sara.pk).exists())

    def test_owner_cannot_remove_themselves(self):
        own_row = RestaurantStaff.objects.get(user=self.amna, branch=self.branch_a)
        self.client.force_login(self.amna)
        response = self.client.post(reverse('restaurants:remove_staff', args=[own_row.pk]), follow=True)
        self.assertContains(response, 'remove the restaurant')
        self.assertTrue(RestaurantStaff.objects.filter(pk=own_row.pk).exists())

    def test_remove_needs_a_post(self):
        self.client.force_login(self.amna)
        url = reverse('restaurants:remove_staff', args=[self.staff_row_sara.pk])
        self.assertEqual(self.client.get(url).status_code, 405)


class BrowseTests(TestCase):
    """The restaurants page without Elasticsearch (SEARCH_ENABLED is off in tests), i.e. the database search."""

    @classmethod
    def setUpTestData(cls):
        build_world(cls)
        cls.closed = Restaurant.objects.create(
            name='Closed C', onboarded_by=cls.superuser, owner=cls.bilal, status=Restaurant.Status.INACTIVE,
        )
        cls.sold_out = MenuItem.objects.create(branch=cls.branch_a, name='Sold Out Kebab', price=Decimal('300'),
                                               is_available=False)
        cls.removed = MenuItem.objects.create(branch=cls.branch_a, name='Old Pulao', price=Decimal('300'),
                                              deleted_at=timezone.now())

    def menu_url(self, branch):
        return reverse('restaurants:menu', args=[branch.pk])

    def test_visitors_see_branches_of_open_restaurants(self):
        response = self.client.get(reverse('restaurants:list'))
        self.assertContains(response, self.menu_url(self.branch_a))
        self.assertContains(response, self.menu_url(self.branch_b))
        self.assertNotContains(response, 'Closed C')

    def test_search_finds_a_branch_by_dish_name(self):
        response = self.client.get(reverse('restaurants:list'), {'q': 'biryani'})
        self.assertContains(response, self.menu_url(self.branch_a))
        self.assertNotContains(response, self.menu_url(self.branch_b))
        self.assertContains(response, 'Search by database')

    def test_search_ignores_deleted_and_sold_out_dishes(self):
        for text in ('pulao', 'kebab'):
            self.assertContains(self.client.get(reverse('restaurants:list'), {'q': text}), 'Nothing matches')

    def test_a_customer_only_sees_branches_that_deliver_to_their_address(self):
        # Kamran's default address: in Lahore, right next to both test branches (5 km radius).
        Address.objects.filter(pk=self.kamran_address.pk).update(is_default=True, lat=Decimal('31.52'), lng=Decimal('74.35'))
        Branch.objects.filter(pk=self.branch_b.pk).update(location=Point(67.0, 24.86, srid=4326))  # Karachi
        self.client.force_login(self.kamran)
        response = self.client.get(reverse('restaurants:list'))
        self.assertContains(response, self.menu_url(self.branch_a))
        self.assertNotContains(response, self.menu_url(self.branch_b))

    def test_menu_shows_available_dishes_only(self):
        response = self.client.get(self.menu_url(self.branch_a))
        self.assertContains(response, 'Biryani A')
        self.assertNotContains(response, 'Sold Out Kebab')
        self.assertNotContains(response, 'Old Pulao')

    def test_a_closed_restaurants_branch_gives_404(self):
        branch = Branch.objects.create(restaurant=self.closed, address='Closed street', location=Point(74.3, 31.5),
                                       delivery_radius=1000, opens_at='10:00', closes_at='22:00')
        self.assertEqual(self.client.get(self.menu_url(branch)).status_code, 404)
