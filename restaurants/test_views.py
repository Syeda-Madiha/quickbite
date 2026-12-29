"""Tests for the owner pages: My restaurants, add a dish, edit a dish.

Run them with:  python manage.py test restaurants
"""

from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from core.testing import build_world

from .models import MenuItem


class OwnerPageTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        build_world(cls)

    def setUp(self):
        self.edit_a = reverse('restaurants:edit_menu_item', args=[self.item_a.pk])
        self.edit_b = reverse('restaurants:edit_menu_item', args=[self.item_b.pk])
        self.add_to_a = reverse('restaurants:add_menu_item', args=[self.branch_a.pk])
        self.add_to_b = reverse('restaurants:add_menu_item', args=[self.branch_b.pk])
        self.dish = {'name': 'Karahi', 'description': '', 'price': '1200', 'prep_minutes': '25', 'is_available': 'on'}

    # ---------- My restaurants ----------

    def test_owner_sees_only_their_own_restaurant(self):
        self.client.force_login(self.amna)
        response = self.client.get(reverse('restaurants:mine'))
        self.assertEqual(list(response.context['restaurants']), [self.restaurant_a])
        self.assertContains(response, 'Biryani A')
        self.assertNotContains(response, 'Burger B')

    def test_customer_and_staff_get_403_on_my_restaurants(self):
        for user in [self.kamran, self.sara, self.rizwan]:
            with self.subTest(user=user.name):
                self.client.force_login(user)
                self.assertEqual(self.client.get(reverse('restaurants:mine')).status_code, 403)

    # ---------- editing a dish ----------

    def test_owner_can_edit_their_own_dish(self):
        self.client.force_login(self.amna)
        response = self.client.post(self.edit_a, {**self.dish, 'name': 'Biryani A', 'price': '550'})

        self.assertRedirects(response, reverse('restaurants:mine'))
        self.item_a.refresh_from_db()
        self.assertEqual(self.item_a.price, Decimal('550'))

    def test_owner_cannot_edit_another_restaurants_dish(self):
        self.client.force_login(self.amna)
        self.assertEqual(self.client.get(self.edit_b).status_code, 404)
        self.assertEqual(self.client.post(self.edit_b, {**self.dish, 'price': '1'}).status_code, 404)
        self.item_b.refresh_from_db()
        self.assertEqual(self.item_b.price, Decimal('700'))  # unchanged

    def test_staff_cannot_edit_even_their_own_branchs_dish(self):
        self.client.force_login(self.sara)
        self.assertEqual(self.client.get(self.edit_a).status_code, 403)

    def test_customer_cannot_edit_a_dish(self):
        self.client.force_login(self.kamran)
        self.assertEqual(self.client.post(self.edit_a, self.dish).status_code, 403)

    def test_price_must_be_more_than_zero(self):
        self.client.force_login(self.amna)
        response = self.client.post(self.edit_a, {**self.dish, 'price': '0'})
        self.assertEqual(response.status_code, 200)
        self.assertFormError(response.context['form'], 'price', 'The price must be more than 0.')

    # ---------- adding a dish ----------

    def test_owner_can_add_a_dish_to_their_branch(self):
        self.client.force_login(self.amna)
        response = self.client.post(self.add_to_a, self.dish)

        self.assertRedirects(response, reverse('restaurants:mine'))
        self.assertTrue(MenuItem.objects.filter(branch=self.branch_a, name='Karahi').exists())

    def test_owner_cannot_add_a_dish_to_another_restaurants_branch(self):
        self.client.force_login(self.amna)
        self.assertEqual(self.client.get(self.add_to_b).status_code, 404)
        self.assertEqual(self.client.post(self.add_to_b, self.dish).status_code, 404)
        self.assertFalse(MenuItem.objects.filter(name='Karahi').exists())

    def test_visitor_is_sent_to_login(self):
        response = self.client.get(self.add_to_a)
        self.assertRedirects(response, f"{reverse('accounts:login')}?next={self.add_to_a}")
