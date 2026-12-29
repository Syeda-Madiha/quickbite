"""Tests for the Orders pages.

Run them with:  python manage.py test orders
"""

from django.test import TestCase
from django.urls import reverse

from core.testing import build_world


class OrderPageTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        build_world(cls)

    def list_of(self, user):
        self.client.force_login(user)
        return self.client.get(reverse('orders:list'))

    def detail_of(self, user, order):
        self.client.force_login(user)
        return self.client.get(reverse('orders:detail', args=[order.pk]))

    # ---------- who may open the pages at all ----------

    def test_visitor_is_sent_to_login(self):
        response = self.client.get(reverse('orders:list'))
        self.assertRedirects(response, f"{reverse('accounts:login')}?next={reverse('orders:list')}")

    def test_user_whose_role_cannot_view_orders_gets_403(self):
        response = self.list_of(self.no_role)
        self.assertEqual(response.status_code, 403)
        self.assertContains(response, "you can't open this page", status_code=403)

    # ---------- the list shows only your orders ----------

    def test_customer_list_has_only_their_orders(self):
        response = self.list_of(self.kamran)
        self.assertEqual(list(response.context['orders']), [self.order_1])

    def test_restaurant_staff_list_has_only_their_branchs_orders(self):
        self.assertEqual(list(self.list_of(self.sara).context['orders']), [self.order_1])

    def test_rider_list_has_only_their_deliveries(self):
        self.assertEqual(list(self.list_of(self.rizwan).context['orders']), [self.order_1])
        self.assertEqual(list(self.list_of(self.other_rider).context['orders']), [])

    def test_admin_list_has_every_order(self):
        self.assertEqual(len(self.list_of(self.admin).context['orders']), 2)

    # ---------- the detail page ----------

    def test_customer_can_open_their_own_order(self):
        response = self.detail_of(self.kamran, self.order_1)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Biryani A')

    def test_someone_elses_order_is_404_not_403(self):
        # 404, so a curious customer can't even tell that order exists.
        self.assertEqual(self.detail_of(self.kamran, self.order_2).status_code, 404)
        self.assertEqual(self.detail_of(self.sara, self.order_2).status_code, 404)
        self.assertEqual(self.detail_of(self.other_rider, self.order_1).status_code, 404)

    def test_owner_can_open_their_branchs_order(self):
        self.assertEqual(self.detail_of(self.amna, self.order_1).status_code, 200)
        self.assertEqual(self.detail_of(self.bilal, self.order_1).status_code, 404)

    # ---------- the header link ----------

    def test_orders_link_shows_only_to_roles_that_can_open_it(self):
        self.client.force_login(self.kamran)
        self.assertContains(self.client.get(reverse('home')), reverse('orders:list'))
        self.client.force_login(self.no_role)
        self.assertNotContains(self.client.get(reverse('home')), reverse('orders:list'))
