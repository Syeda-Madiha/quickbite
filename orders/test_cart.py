"""Tests for the cart (orders/cart.py): it lives in the session, so visitors can use it too.

Run them with:  python manage.py test orders
"""

from decimal import Decimal
from unittest.mock import PropertyMock, patch

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from core.testing import build_world
from restaurants.models import Branch, MenuItem

from .cart import MAX_QUANTITY


class CartTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        build_world(cls)
        cls.item_a2 = MenuItem.objects.create(branch=cls.branch_a, name='Karahi A', price=Decimal('900'))

    def setUp(self):
        # Opening hours depend on the clock; make every branch open for these tests.
        patcher = patch.object(Branch, 'is_open', new_callable=PropertyMock, return_value=True)
        self.is_open = patcher.start()
        self.addCleanup(patcher.stop)

    def add(self, item):
        return self.client.post(reverse('cart:add', args=[item.pk]), follow=True)

    def cart_items(self):
        return self.client.session.get('cart', {}).get('items', {})

    def test_a_visitor_can_add_dishes_and_see_the_count(self):
        response = self.add(self.item_a)
        self.assertContains(response, 'Added Biryani A to your cart.')
        self.add(self.item_a)
        self.add(self.item_a2)
        self.assertEqual(self.cart_items(), {str(self.item_a.pk): 2, str(self.item_a2.pk): 1})

        cart = self.client.get(reverse('cart:detail'))
        self.assertContains(cart, 'cart-count">3<')  # the header badge
        self.assertContains(cart, 'Rs 1900.00')       # 2 x 500 + 900

    def test_dishes_from_a_second_restaurant_are_refused(self):
        self.add(self.item_a)
        response = self.add(self.item_b)
        self.assertContains(response, 'Your cart has dishes from another restaurant.')
        self.assertEqual(list(self.cart_items()), [str(self.item_a.pk)])

    def test_a_closed_branch_is_refused(self):
        self.is_open.return_value = False
        response = self.add(self.item_a)
        self.assertContains(response, 'This restaurant is closed right now.')
        self.assertEqual(self.cart_items(), {})

    def test_a_sold_out_dish_cannot_be_added(self):
        MenuItem.objects.filter(pk=self.item_a.pk).update(is_available=False)
        self.assertEqual(self.client.post(reverse('cart:add', args=[self.item_a.pk])).status_code, 404)

    def test_quantity_0_removes_a_dish_and_too_many_is_refused(self):
        self.add(self.item_a)
        self.add(self.item_a2)
        self.client.post(reverse('cart:update', args=[self.item_a.pk]), {'quantity': 0})
        self.assertEqual(list(self.cart_items()), [str(self.item_a2.pk)])

        response = self.client.post(reverse('cart:update', args=[self.item_a2.pk]),
                                    {'quantity': MAX_QUANTITY + 1}, follow=True)
        self.assertContains(response, f'Choose a quantity from 0 to {MAX_QUANTITY}.')
        self.assertEqual(self.cart_items(), {str(self.item_a2.pk): 1})

    def test_a_dish_removed_from_the_menu_drops_out_of_the_cart(self):
        self.add(self.item_a)
        self.add(self.item_a2)
        MenuItem.objects.filter(pk=self.item_a.pk).update(deleted_at=timezone.now())
        response = self.client.get(reverse('cart:detail'))
        self.assertNotContains(response, 'Biryani A')
        self.assertContains(response, 'Karahi A')

    def test_empty_cart(self):
        self.add(self.item_a)
        self.client.post(reverse('cart:clear'))
        self.assertEqual(self.cart_items(), {})
        self.assertContains(self.client.get(reverse('cart:detail')), 'Your cart is empty.')
