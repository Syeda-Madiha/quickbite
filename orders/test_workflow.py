"""Tests for order status changes (orders/workflow.py and the status buttons).

Run them with:  python manage.py test orders

From core/testing.py: order 1 is from branch A (owner Amna, staff Sara), placed by
Kamran, with rider Rizwan. Order 2 is from branch B (owner Bilal), placed by Hina.
Both start as "placed".
"""

from django.test import TestCase
from django.urls import reverse

from core.testing import build_world, fresh

from .models import Order, OrderStatusHistory
from .workflow import StatusChangeError, can_change, change_status, next_statuses

S = Order.Status


class WorkflowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        build_world(cls)

    def set_status(self, order, status):
        Order.objects.filter(pk=order.pk).update(status=status)
        order.refresh_from_db()

    # ---------- the restaurant ----------

    def test_owner_and_staff_can_accept_or_reject_a_placed_order(self):
        for user in [self.amna, self.sara]:
            with self.subTest(user=user.name):
                self.assertCountEqual(next_statuses(fresh(user), self.order_1), [S.ACCEPTED, S.REJECTED])

    def test_another_restaurant_cannot_accept_the_order(self):
        self.assertFalse(can_change(fresh(self.bilal), self.order_1, S.ACCEPTED))

    def test_accepting_saves_the_status_and_who_did_it(self):
        change_status(self.order_1, S.ACCEPTED, fresh(self.sara))

        self.order_1.refresh_from_db()
        self.assertEqual(self.order_1.status, S.ACCEPTED)
        change = OrderStatusHistory.objects.get(order=self.order_1)
        self.assertEqual((change.status, change.changed_by), (S.ACCEPTED, self.sara))

    # ---------- the customer ----------

    def test_customer_can_cancel_only_while_the_order_is_placed(self):
        kamran = fresh(self.kamran)
        self.assertEqual(next_statuses(kamran, self.order_1), [S.CANCELLED])

        self.set_status(self.order_1, S.ACCEPTED)
        self.assertEqual(next_statuses(fresh(self.kamran), self.order_1), [])

    def test_customer_cannot_cancel_someone_elses_order(self):
        self.assertFalse(can_change(fresh(self.hina), self.order_1, S.CANCELLED))

    def test_customer_cannot_accept_their_own_order(self):
        self.assertFalse(can_change(fresh(self.kamran), self.order_1, S.ACCEPTED))

    # ---------- the rider ----------

    def test_assigned_rider_picks_up_then_delivers(self):
        self.set_status(self.order_1, S.ASSIGNED)
        rizwan = fresh(self.rizwan)
        self.assertEqual(next_statuses(rizwan, self.order_1), [S.PICKED_UP])

        change_status(self.order_1, S.PICKED_UP, rizwan)
        self.order_1.refresh_from_db()
        self.assertEqual(next_statuses(fresh(self.rizwan), self.order_1), [S.DELIVERED])

        change_status(self.order_1, S.DELIVERED, fresh(self.rizwan))
        self.order_1.refresh_from_db()
        self.assertEqual(self.order_1.status, S.DELIVERED)
        self.assertIsNotNone(self.order_1.delivered_at)

    def test_a_different_rider_cannot_pick_up_the_order(self):
        self.set_status(self.order_1, S.ASSIGNED)
        self.assertFalse(can_change(fresh(self.other_rider), self.order_1, S.PICKED_UP))

    def test_restaurant_cannot_do_the_riders_steps(self):
        self.set_status(self.order_1, S.ASSIGNED)
        self.assertFalse(can_change(fresh(self.amna), self.order_1, S.PICKED_UP))

    # ---------- steps that don't exist ----------

    def test_steps_cannot_be_skipped_or_reversed(self):
        amna = fresh(self.amna)
        self.assertFalse(can_change(amna, self.order_1, S.DELIVERED))  # skipping ahead
        self.set_status(self.order_1, S.DELIVERED)
        self.assertEqual(next_statuses(fresh(self.admin), self.order_1), [])  # finished: no way out
        with self.assertRaises(StatusChangeError):
            change_status(self.order_1, S.PLACED, fresh(self.admin))  # backwards, even for an admin

    def test_nonsense_status_is_refused(self):
        with self.assertRaises(StatusChangeError):
            change_status(self.order_1, 'teleported', fresh(self.amna))

    def test_a_refused_change_writes_nothing(self):
        with self.assertRaises(StatusChangeError):
            change_status(self.order_1, S.ACCEPTED, fresh(self.bilal))
        self.order_1.refresh_from_db()
        self.assertEqual(self.order_1.status, S.PLACED)
        self.assertFalse(OrderStatusHistory.objects.exists())

    # ---------- admins ----------

    def test_only_admins_can_cancel_an_accepted_order(self):
        self.set_status(self.order_1, S.ACCEPTED)
        self.assertFalse(can_change(fresh(self.amna), self.order_1, S.CANCELLED))
        self.assertTrue(can_change(fresh(self.admin), self.order_1, S.CANCELLED))


class StatusButtonPageTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        build_world(cls)

    def setUp(self):
        self.detail = reverse('orders:detail', args=[self.order_1.pk])
        self.change = reverse('orders:change_status', args=[self.order_1.pk])

    def test_detail_page_shows_only_the_users_buttons(self):
        self.client.force_login(self.sara)
        response = self.client.get(self.detail)
        self.assertContains(response, 'Accept order')
        self.assertContains(response, 'Reject order')
        self.assertNotContains(response, 'Cancel order')

        self.client.force_login(self.kamran)
        response = self.client.get(self.detail)
        self.assertContains(response, 'Cancel order')
        self.assertNotContains(response, 'Accept order')

    def test_pressing_a_button_changes_the_status(self):
        self.client.force_login(self.sara)
        response = self.client.post(self.change, {'status': S.ACCEPTED}, follow=True)

        self.assertRedirects(response, self.detail)
        self.assertContains(response, f'Order #{self.order_1.pk} is now accepted.')
        self.order_1.refresh_from_db()
        self.assertEqual(self.order_1.status, S.ACCEPTED)

    def test_a_refused_change_shows_an_error_and_changes_nothing(self):
        self.client.force_login(self.kamran)
        response = self.client.post(self.change, {'status': S.ACCEPTED}, follow=True)

        # The page shows the apostrophe in "can't" as &#x27; (Django escapes it), so look for words without it.
        self.assertContains(response, 'change it to')
        self.order_1.refresh_from_db()
        self.assertEqual(self.order_1.status, S.PLACED)

    def test_someone_elses_order_is_404(self):
        self.client.force_login(self.bilal)
        self.assertEqual(self.client.post(self.change, {'status': S.ACCEPTED}).status_code, 404)

    def test_get_is_not_allowed(self):
        self.client.force_login(self.sara)
        self.assertEqual(self.client.get(self.change).status_code, 405)

    def test_visitor_is_sent_to_login(self):
        response = self.client.post(self.change, {'status': S.ACCEPTED})
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('accounts:login'), response['Location'])
