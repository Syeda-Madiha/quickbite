"""Rebuild the branch search index in Elasticsearch.

    python manage.py search_index

Run it once to create the index, after `seed` (which uses bulk_create and so
sends no signals), or whenever the index might have missed changes, e.g. while
Elasticsearch was down. Searches keep working while it runs: it fills a new
index and switches over at the end (see restaurants.search.rebuild_index).
"""

import time

from django.core.management.base import BaseCommand, CommandError

from restaurants.search import SearchUnavailable, rebuild_index


class Command(BaseCommand):
    help = 'Rebuild the branch search index in Elasticsearch.'

    def handle(self, *args, **options):
        started = time.monotonic()
        try:
            index, count = rebuild_index()
        except SearchUnavailable as error:
            raise CommandError(f'Search is not available: {error}') from error
        except Exception as error:  # e.g. Elasticsearch is not running
            raise CommandError(f'Could not rebuild the index: {error}') from error
        self.stdout.write(self.style.SUCCESS(
            f'Indexed {count} branches into {index} in {time.monotonic() - started:.1f}s.'
        ))
