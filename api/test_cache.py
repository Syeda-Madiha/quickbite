"""Tests for caching (core/cache.py) and rate limits. Run them with:
python manage.py test api

The tests use an in-memory cache instead of Redis (see TESTING in settings).

captureOnCommitCallbacks(execute=True): a test runs inside a transaction that is
never committed, so on_commit() functions (which clear the cache) would never run.
This runs them, as a real commit would.
"""

from django.urls import reverse

from core.testing import PASSWORD
from restaurants.models import MenuItem

from .tests import ApiTestCase


class CacheTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.menu_url = reverse('api:menuitem-list')
        self.restaurants_url = reverse('api:restaurant-list')

    def get_menu(self):
        return self.client.get(self.menu_url, {'branch': self.branch_a.pk})

    def test_second_request_comes_from_the_cache(self):
        first = self.client.get(self.restaurants_url)
        second = self.client.get(self.restaurants_url)

        self.assertEqual(first['X-Cache'], 'MISS')
        self.assertEqual(second['X-Cache'], 'HIT')
        self.assertEqual(first.data, second.data)

    def test_cached_answer_needs_no_database_queries(self):
        self.get_menu()  # fills the cache
        # A visitor gets the cached menu without a single database query.
        with self.assertNumQueries(0):
            self.assertEqual(self.get_menu()['X-Cache'], 'HIT')

    def test_changing_a_dish_clears_that_branchs_menu(self):
        self.get_menu()
        self.login(self.amna)
        with self.captureOnCommitCallbacks(execute=True):
            self.client.patch(reverse('api:menuitem-detail', args=[self.item_a.pk]), {'price': '999.00'})
        self.client.force_authenticate(None)

        response = self.get_menu()
        self.assertEqual(response['X-Cache'], 'MISS')
        self.assertEqual(response.data['results'][0]['price'], '999.00')

    def test_changing_a_dish_keeps_other_branches_cached(self):
        self.client.get(self.menu_url, {'branch': self.branch_b.pk})
        with self.captureOnCommitCallbacks(execute=True):
            MenuItem.objects.filter(pk=self.item_a.pk).get().save()  # a branch A dish

        self.assertEqual(self.client.get(self.menu_url, {'branch': self.branch_b.pk})['X-Cache'], 'HIT')

    def test_adding_a_dish_shows_up_in_the_menu(self):
        self.get_menu()
        with self.captureOnCommitCallbacks(execute=True):
            MenuItem.objects.create(branch=self.branch_a, name='Karahi', price='1200')

        names = [d['name'] for d in self.get_menu().data['results']]
        self.assertIn('Karahi', names)

    def test_renaming_a_restaurant_clears_the_restaurant_list(self):
        self.client.get(self.restaurants_url)
        with self.captureOnCommitCallbacks(execute=True):
            self.restaurant_a.name = 'New Name'
            self.restaurant_a.save()

        response = self.client.get(self.restaurants_url)
        self.assertEqual(response['X-Cache'], 'MISS')
        self.assertIn('New Name', [r['name'] for r in response.data['results']])

    def test_errors_are_not_cached(self):
        for _ in range(2):
            response = self.client.get(self.restaurants_url, {'page': 99})
            self.assertEqual(response.status_code, 404)
            self.assertNotIn('X-Cache', response)


class RateLimitTests(ApiTestCase):
    def test_sixth_login_try_in_a_minute_is_refused(self):
        url = reverse('api:token')
        for _ in range(5):
            self.assertEqual(self.client.post(url, {'phone': self.kamran.phone, 'password': 'wrong'}).status_code, 401)

        # Even the right password is refused now, until the minute is over.
        response = self.client.post(url, {'phone': self.kamran.phone, 'password': PASSWORD})
        self.assertEqual(response.status_code, 429)  # Too Many Requests
        self.assertIn('Retry-After', response)
