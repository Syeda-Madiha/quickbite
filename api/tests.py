"""API tests. Run them with:  python manage.py test api

APIClient is Django's test client for APIs: it sends and reads JSON.
force_authenticate() logs a user in for the test without a password.

From core/testing.py: Amna owns restaurant A (branch A, "Biryani A"), Bilal owns
restaurant B (branch B, "Burger B"), Sara is staff at branch A. Order 1 is
Kamran's, from branch A, with rider Rizwan. Order 2 is Hina's, from branch B.
"""

from django.core.cache import cache
from django.urls import reverse
from rest_framework.test import APITestCase

from core.testing import PASSWORD, build_world
from orders.models import Order
from restaurants.models import MenuItem, Restaurant


class ApiTestCase(APITestCase):
    @classmethod
    def setUpTestData(cls):
        build_world(cls)

    def setUp(self):
        # Start every test with an empty cache: no cached answers, and no rate-limit
        # counts left over from earlier tests.
        cache.clear()

    def login(self, user):
        self.client.force_authenticate(user)


class ApiRootTests(ApiTestCase):
    def test_front_page_lists_the_endpoints_for_everyone(self):
        response = self.client.get(reverse('api:api-root'))
        self.assertEqual(response.status_code, 200)
        self.assertIn('orders', response.data)


class RestaurantApiTests(ApiTestCase):
    def test_anyone_can_list_open_restaurants_with_branches(self):
        response = self.client.get(reverse('api:restaurant-list'))

        self.assertEqual(response.status_code, 200)
        names = [r['name'] for r in response.data['results']]
        self.assertCountEqual(names, [self.restaurant_a.name, self.restaurant_b.name])
        first = response.data['results'][0]
        self.assertIn('latitude', first['branches'][0])

    def test_closed_restaurants_are_hidden(self):
        Restaurant.objects.filter(pk=self.restaurant_b.pk).update(status=Restaurant.Status.INACTIVE)
        response = self.client.get(reverse('api:restaurant-detail', args=[self.restaurant_b.pk]))
        self.assertEqual(response.status_code, 404)

    def test_restaurants_cannot_be_changed_through_the_api(self):
        self.login(self.amna)
        response = self.client.patch(reverse('api:restaurant-detail', args=[self.restaurant_a.pk]), {'name': 'X'})
        self.assertEqual(response.status_code, 405)  # Method not allowed: the endpoint is read-only


class MenuItemApiTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.list_url = reverse('api:menuitem-list')
        self.item_a_url = reverse('api:menuitem-detail', args=[self.item_a.pk])
        self.item_b_url = reverse('api:menuitem-detail', args=[self.item_b.pk])

    def test_anyone_can_read_a_branch_menu(self):
        response = self.client.get(self.list_url, {'branch': self.branch_a.pk})
        self.assertEqual(response.status_code, 200)
        self.assertEqual([d['name'] for d in response.data['results']], ['Biryani A'])

    def test_bad_branch_filter_is_a_400(self):
        self.assertEqual(self.client.get(self.list_url, {'branch': 'abc'}).status_code, 400)

    def test_owner_adds_a_dish_to_their_branch(self):
        self.login(self.amna)
        response = self.client.post(self.list_url, {'branch': self.branch_a.pk, 'name': 'Karahi', 'price': '1200.00'})

        self.assertEqual(response.status_code, 201)
        self.assertTrue(MenuItem.objects.filter(branch=self.branch_a, name='Karahi').exists())

    def test_owner_cannot_add_a_dish_to_another_restaurant(self):
        self.login(self.amna)
        response = self.client.post(self.list_url, {'branch': self.branch_b.pk, 'name': 'Karahi', 'price': '1200'})

        self.assertEqual(response.status_code, 400)
        self.assertIn('branch', response.data)
        self.assertFalse(MenuItem.objects.filter(name='Karahi').exists())

    def test_price_must_be_more_than_zero(self):
        self.login(self.amna)
        response = self.client.post(self.list_url, {'branch': self.branch_a.pk, 'name': 'Free', 'price': '0'})
        self.assertEqual(response.status_code, 400)
        self.assertIn('price', response.data)

    def test_owner_changes_their_dish(self):
        self.login(self.amna)
        response = self.client.patch(self.item_a_url, {'price': '550.00'})

        self.assertEqual(response.status_code, 200)
        self.item_a.refresh_from_db()
        self.assertEqual(str(self.item_a.price), '550.00')

    def test_a_dish_cannot_be_moved_to_another_branch(self):
        self.login(self.amna)
        self.client.patch(self.item_a_url, {'branch': self.branch_b.pk})
        self.item_a.refresh_from_db()
        self.assertEqual(self.item_a.branch, self.branch_a)

    def test_owner_cannot_change_another_restaurants_dish(self):
        self.login(self.amna)
        response = self.client.patch(self.item_b_url, {'price': '1.00'})

        self.assertEqual(response.status_code, 404)
        self.item_b.refresh_from_db()
        self.assertEqual(str(self.item_b.price), '700.00')

    def test_customer_and_staff_cannot_change_menus(self):
        for user in [self.kamran, self.sara]:
            with self.subTest(user=user.name):
                self.login(user)
                self.assertEqual(self.client.patch(self.item_a_url, {'price': '1.00'}).status_code, 403)

    def test_visitor_cannot_change_menus(self):
        # 401 = not logged in (403 is for a logged-in user whose role isn't allowed).
        self.assertEqual(self.client.patch(self.item_a_url, {'price': '1.00'}).status_code, 401)

    def test_delete_hides_the_dish_but_keeps_the_row(self):
        self.login(self.amna)
        response = self.client.delete(self.item_a_url)

        self.assertEqual(response.status_code, 204)
        self.item_a.refresh_from_db()
        self.assertIsNotNone(self.item_a.deleted_at)
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(self.item_a_url).status_code, 404)


class OrderApiTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.list_url = reverse('api:order-list')
        self.order_1_url = reverse('api:order-detail', args=[self.order_1.pk])
        self.status_url = reverse('api:order-change-status', args=[self.order_1.pk])

    def order_ids(self, user):
        self.login(user)
        response = self.client.get(self.list_url)
        self.assertEqual(response.status_code, 200)
        return [o['id'] for o in response.data['results']]

    def test_each_user_lists_only_their_orders(self):
        self.assertEqual(self.order_ids(self.kamran), [self.order_1.pk])
        self.assertEqual(self.order_ids(self.hina), [self.order_2.pk])
        self.assertEqual(self.order_ids(self.amna), [self.order_1.pk])
        self.assertEqual(self.order_ids(self.sara), [self.order_1.pk])
        self.assertEqual(self.order_ids(self.rizwan), [self.order_1.pk])
        self.assertCountEqual(self.order_ids(self.admin), [self.order_1.pk, self.order_2.pk])

    def test_visitor_and_user_without_a_role_are_refused(self):
        self.assertEqual(self.client.get(self.list_url).status_code, 401)
        self.login(self.no_role)
        self.assertEqual(self.client.get(self.list_url).status_code, 403)

    def test_someone_elses_order_is_404(self):
        self.login(self.hina)
        self.assertEqual(self.client.get(self.order_1_url).status_code, 404)

    def test_detail_has_items_history_and_the_users_next_steps(self):
        self.login(self.sara)
        response = self.client.get(self.order_1_url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['items'][0]['item_name'], self.order_1_item.item_name)
        self.assertCountEqual(response.data['allowed_next_statuses'], ['accepted', 'rejected'])
        self.assertNotIn('commission_amount', response.data)  # the money split stays private

    def test_staff_accepts_an_order(self):
        self.login(self.sara)
        response = self.client.post(self.status_url, {'status': 'accepted'})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['status'], 'accepted')
        self.assertEqual(response.data['history'][-1]['changed_by'], self.sara.name)
        self.order_1.refresh_from_db()
        self.assertEqual(self.order_1.status, Order.Status.ACCEPTED)

    def test_customer_cancels_their_placed_order(self):
        self.login(self.kamran)
        response = self.client.post(self.status_url, {'status': 'cancelled'})
        self.assertEqual(response.status_code, 200)

    def test_step_not_allowed_is_a_400_and_changes_nothing(self):
        self.login(self.kamran)
        response = self.client.post(self.status_url, {'status': 'accepted'})

        self.assertEqual(response.status_code, 400)
        self.assertIn('status', response.data)
        self.order_1.refresh_from_db()
        self.assertEqual(self.order_1.status, Order.Status.PLACED)

    def test_unknown_or_missing_status_is_a_400(self):
        self.login(self.sara)
        self.assertEqual(self.client.post(self.status_url, {'status': 'teleported'}).status_code, 400)
        self.assertEqual(self.client.post(self.status_url, {}).status_code, 400)

    def test_cannot_change_someone_elses_order(self):
        self.login(self.bilal)
        self.assertEqual(self.client.post(self.status_url, {'status': 'accepted'}).status_code, 404)

    def test_orders_are_read_only_apart_from_status(self):
        self.login(self.admin)
        self.assertEqual(self.client.patch(self.order_1_url, {'total': '1.00'}).status_code, 405)
        self.assertEqual(self.client.delete(self.order_1_url).status_code, 405)


class MeApiTests(ApiTestCase):
    def test_me_shows_the_user_and_their_roles(self):
        self.login(self.amna)
        response = self.client.get(reverse('api:me'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['name'], self.amna.name)
        self.assertEqual(response.data['roles'], ['Restaurant owner'])

    def test_me_needs_login(self):
        self.assertEqual(self.client.get(reverse('api:me')).status_code, 401)


class JwtLoginTests(ApiTestCase):
    """Logging in with a JWT token instead of the session cookie."""

    def get_tokens(self, phone, password=PASSWORD):
        return self.client.post(reverse('api:token'), {'phone': phone, 'password': password})

    def test_phone_and_password_give_an_access_and_a_refresh_token(self):
        response = self.get_tokens(self.kamran.phone)

        self.assertEqual(response.status_code, 200)
        self.assertIn('access', response.data)
        self.assertIn('refresh', response.data)

    def test_wrong_password_gives_no_token(self):
        response = self.get_tokens(self.kamran.phone, 'wrong-password')
        self.assertEqual(response.status_code, 401)
        self.assertNotIn('access', response.data)

    def test_access_token_logs_the_user_in(self):
        access = self.get_tokens(self.kamran.phone).data['access']
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {access}')

        response = self.client.get(reverse('api:order-list'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual([o['id'] for o in response.data['results']], [self.order_1.pk])

    def test_a_fake_token_is_refused(self):
        self.client.credentials(HTTP_AUTHORIZATION='Bearer not-a-real-token')
        self.assertEqual(self.client.get(reverse('api:me')).status_code, 401)

    def test_refresh_token_gives_a_new_access_token(self):
        refresh = self.get_tokens(self.kamran.phone).data['refresh']
        response = self.client.post(reverse('api:token_refresh'), {'refresh': refresh})

        self.assertEqual(response.status_code, 200)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {response.data['access']}")
        self.assertEqual(self.client.get(reverse('api:me')).data['name'], self.kamran.name)

    def test_blocked_user_gets_no_token_and_their_old_token_stops_working(self):
        access = self.get_tokens(self.kamran.phone).data['access']
        type(self.kamran).objects.filter(pk=self.kamran.pk).update(status='blocked')

        self.assertEqual(self.get_tokens(self.kamran.phone).status_code, 401)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {access}')
        self.assertEqual(self.client.get(reverse('api:me')).status_code, 401)


class ApiDocsTests(ApiTestCase):
    def test_docs_page_and_schema_are_public(self):
        self.assertEqual(self.client.get(reverse('api:docs')).status_code, 200)
        schema = self.client.get(reverse('api:schema'))
        self.assertEqual(schema.status_code, 200)
        self.assertIn(b'/api/orders/{id}/status/', schema.content)
