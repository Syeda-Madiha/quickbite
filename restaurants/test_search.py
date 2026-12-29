"""Tests for branch search (restaurants/search.py).

Run them with:  python manage.py test restaurants

Two kinds:
  - SearchCodeTests check our code without Elasticsearch: the documents, the
    query, paging, the fallback, the signals. They always run.
  - ElasticsearchTests send real searches to Elasticsearch, into a separate
    test index ("quickbite-test-restaurants-...") that they delete afterwards.
    They're skipped when Elasticsearch isn't running.
"""

from decimal import Decimal
from unittest import mock, skipUnless

from django.contrib.gis.geos import Point
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import Address
from core.testing import build_world

from . import search
from .models import Branch, MenuItem, Restaurant


def elasticsearch_is_running():
    try:
        return search.client().ping()
    except Exception:
        return False


class SearchCodeTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        build_world(cls)
        MenuItem.objects.create(branch=cls.branch_a, name='Gone Pulao', price=Decimal('1'), deleted_at=timezone.now())
        MenuItem.objects.create(branch=cls.branch_a, name='Sold Out Kebab', price=Decimal('1'), is_available=False)

    def test_a_document_has_the_branchs_live_dishes_and_location(self):
        branch = search.branches_for_indexing().get(pk=self.branch_a.pk)
        document = search.document_for(branch)
        self.assertEqual(document['branch_id'], self.branch_a.pk)
        self.assertEqual(document['restaurant_name'], 'A')
        self.assertEqual(document['dishes'], ['Biryani A'])  # not the deleted or sold-out ones
        self.assertEqual(document['address'], 'Gulberg')
        self.assertEqual(document['location'], {'lat': 31.52, 'lon': 74.35})
        self.assertEqual(document['delivery_radius'], 5000)
        self.assertTrue(document['is_active'])

    def test_the_query_adds_the_delivery_check_only_with_an_address(self):
        without = search._query('biryani')
        self.assertEqual(len(without['bool']['filter']), 1)  # only "restaurant is active"
        with_address = search._query('biryani', near=self.kamran_address)
        script = with_address['bool']['filter'][1]['script']['script']
        self.assertIn('arcDistance', script['source'])
        self.assertEqual(script['params'], {'lat': 31.5, 'lon': 74.3})

    def test_search_results_page_in_elasticsearchs_order(self):
        # Pretend Elasticsearch found branch B first, then branch A.
        def fake_search(text, near=None, offset=0, limit=20):
            ids = [self.branch_b.pk, self.branch_a.pk]
            return ids[offset:offset + limit], len(ids)

        with mock.patch.object(search, 'search', side_effect=fake_search):
            results = search.SearchResults('x', Branch.objects.all())
            self.assertEqual(results.count(), 2)
            self.assertEqual(results[0:2], [self.branch_b, self.branch_a])
            self.assertEqual(results[1:2], [self.branch_a])

    @override_settings(SEARCH_ENABLED=True)
    def test_the_page_uses_elasticsearch_when_it_answers(self):
        with mock.patch.object(search, 'search', return_value=([self.branch_b.pk], 1)):
            response = self.client.get(reverse('restaurants:list'), {'q': 'burger'})
        self.assertContains(response, 'Search by elasticsearch')
        self.assertContains(response, reverse('restaurants:menu', args=[self.branch_b.pk]))
        self.assertNotContains(response, reverse('restaurants:menu', args=[self.branch_a.pk]))

    @override_settings(SEARCH_ENABLED=True)
    def test_the_page_falls_back_to_the_database_when_elasticsearch_is_down(self):
        with mock.patch.object(search, 'search', side_effect=search.SearchUnavailable('down')):
            with self.assertLogs('restaurants.views', level='WARNING'):
                response = self.client.get(reverse('restaurants:list'), {'q': 'biryani'})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Search by database')
        self.assertContains(response, reverse('restaurants:menu', args=[self.branch_a.pk]))

    @override_settings(SEARCH_ENABLED=True)
    def test_saving_a_dish_reindexes_its_branch_after_commit(self):
        with mock.patch.object(search, 'index_branches') as index_branches:
            with self.captureOnCommitCallbacks(execute=True):
                MenuItem.objects.filter(pk=self.item_a.pk).first().save()
        index_branches.assert_called_once_with([self.branch_a.pk])

    @override_settings(SEARCH_ENABLED=True)
    def test_renaming_a_restaurant_reindexes_all_its_branches(self):
        second = Branch.objects.create(restaurant=self.restaurant_a, address='Johar Town', location=Point(74.3, 31.5),
                                       delivery_radius=3000, opens_at='10:00', closes_at='22:00')
        with mock.patch.object(search, 'index_branches') as index_branches:
            with self.captureOnCommitCallbacks(execute=True):
                self.restaurant_a.name = 'A Renamed'
                self.restaurant_a.save()
        self.assertEqual(sorted(index_branches.call_args.args[0]), sorted([self.branch_a.pk, second.pk]))

    @override_settings(SEARCH_ENABLED=True)
    def test_a_search_outage_does_not_break_saving_a_dish(self):
        with mock.patch.object(search, 'index_branches', side_effect=search.SearchUnavailable('down')):
            with self.assertLogs('restaurants.search', level='WARNING'):
                with self.captureOnCommitCallbacks(execute=True):
                    self.item_a.save()

    def test_nothing_is_sent_while_search_is_turned_off(self):
        with mock.patch.object(search, 'index_branches') as index_branches:
            with self.captureOnCommitCallbacks(execute=True):
                self.item_a.save()
        index_branches.assert_not_called()


@skipUnless(elasticsearch_is_running(), 'Elasticsearch is not running')
@override_settings(SEARCH_ENABLED=True, SEARCH_INDEX='quickbite-test-restaurants')
class ElasticsearchTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        build_world(cls)
        cls.karachi = Branch.objects.create(
            restaurant=cls.restaurant_b, address='Clifton, Karachi', location=Point(67.03, 24.81, srid=4326),
            delivery_radius=5000, opens_at='10:00', closes_at='23:00',
        )
        MenuItem.objects.create(branch=cls.karachi, name='Chicken Biryani', price=Decimal('450'))
        cls.closed = Restaurant.objects.create(name='Biryani Closed', onboarded_by=cls.superuser, owner=cls.bilal,
                                               status=Restaurant.Status.INACTIVE)
        cls.closed_branch = Branch.objects.create(
            restaurant=cls.closed, address='Gulberg', location=Point(74.35, 31.52, srid=4326),
            delivery_radius=5000, opens_at='10:00', closes_at='23:00',
        )

    def setUp(self):
        search.rebuild_index()
        self.addCleanup(search.delete_index)

    def ids(self, text, near=None):
        return search.search(text, near)[0]

    def test_finds_a_branch_by_dish_and_skips_closed_restaurants(self):
        self.assertCountEqual(self.ids('biryani'), [self.branch_a.pk, self.karachi.pk])

    def test_forgives_a_typo(self):
        self.assertIn(self.branch_a.pk, self.ids('biriyani'))

    def test_matches_the_start_of_a_restaurant_name(self):
        Restaurant.objects.filter(pk=self.restaurant_a.pk).update(name='Savour Foods')
        search.index_branches([self.branch_a.pk])
        search.refresh()
        self.assertEqual(self.ids('savo'), [self.branch_a.pk])

    def test_only_branches_that_deliver_to_the_address(self):
        lahore = Address(lat=Decimal('31.52'), lng=Decimal('74.35'))
        self.assertEqual(self.ids('biryani', near=lahore), [self.branch_a.pk])

    def test_a_deleted_branch_disappears_from_the_index(self):
        branch_pk = self.karachi.pk
        self.karachi.delete()
        search.index_branches([branch_pk])
        search.refresh()
        self.assertNotIn(branch_pk, self.ids('biryani'))

    def test_the_page_shows_elasticsearch_results(self):
        response = self.client.get(reverse('restaurants:list'), {'q': 'biriyani'})
        self.assertContains(response, 'Search by elasticsearch')
        self.assertContains(response, reverse('restaurants:menu', args=[self.branch_a.pk]))

    def test_a_rebuild_switches_the_alias_and_deletes_the_old_index(self):
        first = search._our_indices()
        search.rebuild_index()
        second = search._our_indices()
        self.assertEqual(len(second), 1)
        self.assertNotEqual(first, second)
        self.assertFalse(search.client().indices.exists(index=first[0]))
