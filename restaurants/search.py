"""Branch search with Elasticsearch.

Why not just the database? A LIKE '%biryani%' query can't use an index, so it
reads every row, and it only finds the exact text. Elasticsearch keeps an
index made for searching:
  - it ranks the best matches first (a restaurant NAMED "Biryani House" comes
    before one that only has biryani on its menu),
  - it forgives typos ("biriyani" still finds "Biryani"),
  - it matches the start of words, as you type ("bir" finds "Biryani"),
  - and it stays fast with many rows.

How the data gets there:
  - Each branch is one document: its restaurant's name, its live dishes, its
    address, its location and delivery radius (see document_for()).
  - When a restaurant, branch or dish is saved or deleted, the signal
    receivers at the bottom re-index the branches it touches, after the
    database transaction commits.
  - `python manage.py search_index` rebuilds the whole index. Run it once at
    the start, and after `seed` (bulk_create sends no signals).

The local Elasticsearch is shared with other projects, so QuickBite only ever
touches indices whose names start with settings.SEARCH_INDEX.

The same code works with OpenSearch, which started as a copy of Elasticsearch
7.10: only the client library would change.
"""

import logging
import warnings
from functools import lru_cache

from django.conf import settings
from django.db import transaction
from django.db.models import Prefetch
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver
from django.utils import timezone

from .models import Branch, MenuItem, Restaurant

logger = logging.getLogger(__name__)


class SearchUnavailable(Exception):
    """Elasticsearch is turned off, down, or answered with an error."""


# ---------- the index: how text is stored ----------

INDEX_SETTINGS = {
    'settings': {
        'number_of_shards': 1,
        'number_of_replicas': 0,  # one local node: no copies to keep
        'analysis': {
            'filter': {
                # Splits each word into its beginnings: "biryani" -> "bi", "bir", "biry", ...
                # Used by restaurant_name.autocomplete, so the start of a word already matches.
                'prefixes': {'type': 'edge_ngram', 'min_gram': 2, 'max_gram': 15},
            },
            'analyzer': {
                # lowercase + asciifolding: "Café" and "cafe" are the same word.
                'folded': {'tokenizer': 'standard', 'filter': ['lowercase', 'asciifolding']},
                'autocomplete': {'tokenizer': 'standard', 'filter': ['lowercase', 'asciifolding', 'prefixes']},
            },
        },
    },
    'mappings': {
        'dynamic': 'strict',  # a typo in a field name is an error, not a silent new field
        'properties': {
            'branch_id': {'type': 'integer'},
            'restaurant_id': {'type': 'integer'},
            'restaurant_name': {
                'type': 'text', 'analyzer': 'folded',
                'fields': {
                    'autocomplete': {'type': 'text', 'analyzer': 'autocomplete', 'search_analyzer': 'folded'},
                    'raw': {'type': 'keyword'},  # the exact name, for sorting A to Z
                },
            },
            'dishes': {'type': 'text', 'analyzer': 'folded'},
            'address': {'type': 'text', 'analyzer': 'folded'},
            'location': {'type': 'geo_point'},
            'delivery_radius': {'type': 'integer'},  # metres
            'is_active': {'type': 'boolean'},        # the restaurant is open for business
        },
    },
}


@lru_cache(maxsize=1)
def client():
    from elasticsearch import Elasticsearch

    # Security is off on the local cluster; don't warn about it on every request.
    warnings.filterwarnings('ignore', message='Elasticsearch built-in security features are not enabled')
    # Short timeouts and no retries: if search is slow or down, the page falls
    # back to the database quickly instead of hanging.
    return Elasticsearch(settings.ELASTICSEARCH_URL, timeout=2, max_retries=0)


def _check_enabled():
    if not settings.SEARCH_ENABLED:
        raise SearchUnavailable('Search is turned off (SEARCH_ENABLED=False).')


# ---------- documents: what is stored for each branch ----------

def branches_for_indexing():
    """Branches with everything document_for() needs, in 2 queries instead of thousands."""
    live_dishes = MenuItem.objects.filter(deleted_at__isnull=True, is_available=True).only('branch_id', 'name')
    return (
        Branch.objects.select_related('restaurant').order_by('pk')
        .prefetch_related(Prefetch('menu_items', queryset=live_dishes))
    )


def document_for(branch):
    return {
        'branch_id': branch.pk,
        'restaurant_id': branch.restaurant_id,
        'restaurant_name': branch.restaurant.name,
        'dishes': sorted({item.name for item in branch.menu_items.all()}),
        'address': branch.address,
        'location': {'lat': branch.location.y, 'lon': branch.location.x},
        'delivery_radius': branch.delivery_radius,
        'is_active': branch.restaurant.status == Restaurant.Status.ACTIVE,
    }


# ---------- keeping the index up to date ----------

def index_branches(branch_ids):
    """Write these branches' documents again; remove the ones that no longer exist."""
    _check_enabled()
    from elasticsearch import ElasticsearchException, helpers

    branch_ids = set(branch_ids)
    found = {branch.pk: branch for branch in branches_for_indexing().filter(pk__in=branch_ids)}
    actions = [
        {'_index': settings.SEARCH_INDEX, '_id': pk, '_source': document_for(found[pk])} if pk in found
        else {'_op_type': 'delete', '_index': settings.SEARCH_INDEX, '_id': pk}
        for pk in branch_ids
    ]
    try:
        # raise_on_error=False: deleting a document that was never indexed isn't a problem.
        helpers.bulk(client(), actions, raise_on_error=False)
    except ElasticsearchException as error:
        raise SearchUnavailable(str(error)) from error


def rebuild_index(chunk_size=500):
    """Build a fresh index with every branch, then point the alias at it.

    Searches always use the alias (settings.SEARCH_INDEX). The new index has a
    timestamp in its name and is filled while the old one keeps answering.
    Then one atomic alias switch makes it live, and the old index is deleted,
    so a search never sees a half-built index.

    Returns (new index name, number of branches indexed).
    """
    _check_enabled()
    from elasticsearch import helpers

    es = client()
    alias = settings.SEARCH_INDEX
    new_index = f'{alias}-{timezone.now():%Y%m%d%H%M%S%f}'
    es.indices.create(index=new_index, body=INDEX_SETTINGS)

    actions = (
        {'_index': new_index, '_id': branch.pk, '_source': document_for(branch)}
        for branch in branches_for_indexing().iterator(chunk_size=chunk_size)
    )
    indexed, _ = helpers.bulk(es, actions, chunk_size=chunk_size, request_timeout=120)
    es.indices.refresh(index=new_index)

    old_indices = _our_indices()
    switch = [{'remove': {'index': name, 'alias': alias}} for name in old_indices]
    switch.append({'add': {'index': new_index, 'alias': alias}})
    es.indices.update_aliases(body={'actions': switch})
    for name in old_indices:
        es.indices.delete(index=name, ignore=[404])
    return new_index, indexed


def _our_indices():
    """The indices the alias points at now. Only names that start with ours, never another project's."""
    es = client()
    alias = settings.SEARCH_INDEX
    if not es.indices.exists_alias(name=alias):
        return []
    return [name for name in es.indices.get_alias(name=alias) if name.startswith(f'{alias}-')]


def delete_index():
    """Remove QuickBite's index (used by the tests to clean up after themselves)."""
    _check_enabled()
    for name in _our_indices():
        client().indices.delete(index=name, ignore=[404])


def refresh():
    """Make the latest changes searchable now (normally it happens within a second)."""
    _check_enabled()
    client().indices.refresh(index=settings.SEARCH_INDEX)


# ---------- searching ----------

def _query(text, near=None):
    filters = [{'term': {'is_active': True}}]  # closed restaurants never show up
    if near is not None:
        # Same rule as the database version: the address must be inside this
        # branch's own delivery radius. Every branch has a different radius, so
        # it's a small script run on each match, not one fixed distance.
        filters.append({'script': {'script': {
            'source': "doc['location'].arcDistance(params.lat, params.lon) <= doc['delivery_radius'].value",
            'params': {'lat': float(near.lat), 'lon': float(near.lng)},
        }}})
    return {
        'bool': {
            'filter': filters,
            'should': [
                # Best: the words are in the restaurant's name (a typo or two is fine).
                {'multi_match': {
                    'query': text, 'fields': ['restaurant_name^4', 'restaurant_name.autocomplete^2'],
                    'fuzziness': 'AUTO', 'prefix_length': 1, 'operator': 'and',
                }},
                # Also good: a dish or the branch's address matches.
                {'multi_match': {
                    'query': text, 'fields': ['dishes^2', 'address'],
                    'fuzziness': 'AUTO', 'prefix_length': 1,
                }},
            ],
            'minimum_should_match': 1,
        }
    }


def search(text, near=None, offset=0, limit=20):
    """Search branches. Returns (branch ids, best match first; total number of matches).

    near: an Address. When given, only branches that deliver there are returned.
    """
    _check_enabled()
    from elasticsearch import ElasticsearchException

    body = {
        'query': _query(text, near),
        'from': offset, 'size': limit,
        '_source': False,         # only the ids; the page loads the rows from PostgreSQL
        'track_total_hits': True,  # the exact count, for "Page 1 of 7"
        'sort': ['_score', {'restaurant_name.raw': 'asc'}, {'branch_id': 'asc'}],  # ties: A to Z
    }
    try:
        result = client().search(index=settings.SEARCH_INDEX, body=body)
    except ElasticsearchException as error:
        raise SearchUnavailable(str(error)) from error
    return [int(hit['_id']) for hit in result['hits']['hits']], result['hits']['total']['value']


class SearchResults:
    """Lets Django's Paginator page through Elasticsearch results.

    Paginator only needs count() and slicing ([start:end]). Each page asks
    Elasticsearch for just that page's ids, then loads those branches from
    PostgreSQL and puts them back in Elasticsearch's order.
    """

    def __init__(self, text, queryset, near=None):
        self.text = text
        self.queryset = queryset
        self.near = near
        self._total = None

    def count(self):
        if self._total is None:
            _, self._total = search(self.text, self.near, limit=0)
        return self._total

    def __len__(self):
        return self.count()

    def __getitem__(self, item):
        if not isinstance(item, slice):
            raise TypeError('SearchResults only supports slices, e.g. results[0:20]')
        start = item.start or 0
        stop = item.stop if item.stop is not None else start + 20
        ids, self._total = search(self.text, self.near, offset=start, limit=max(stop - start, 0))
        rows = self.queryset.in_bulk(ids)
        return [rows[pk] for pk in ids if pk in rows]


# ---------- signals: re-index after a change ----------

def _reindex_after_commit(branch_ids):
    """Re-index once the transaction commits, so we never index data that gets rolled back.

    A failure must not break saving a dish, so it's logged, not raised.
    `python manage.py search_index` repairs anything that was missed.
    """
    branch_ids = [pk for pk in branch_ids if pk is not None]
    if not settings.SEARCH_ENABLED or not branch_ids:
        return

    def reindex():
        try:
            index_branches(branch_ids)
        except SearchUnavailable as error:
            logger.warning('Could not update the search index for branches %s: %s', branch_ids, error)

    transaction.on_commit(reindex)


@receiver(post_save, sender=Restaurant, dispatch_uid='search_restaurant_saved')
def _restaurant_saved(sender, instance, **kwargs):
    # A new name or status changes every one of its branches' documents.
    _reindex_after_commit(list(instance.branches.values_list('pk', flat=True)))


@receiver([post_save, post_delete], sender=Branch, dispatch_uid='search_branch_changed')
def _branch_changed(sender, instance, **kwargs):
    _reindex_after_commit([instance.pk])  # after a delete, index_branches() removes it


@receiver([post_save, post_delete], sender=MenuItem, dispatch_uid='search_menu_item_changed')
def _menu_item_changed(sender, instance, **kwargs):
    _reindex_after_commit([instance.branch_id])
