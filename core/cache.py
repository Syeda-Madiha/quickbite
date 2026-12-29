"""Caching public data in Redis, and clearing it when the data changes.

The hard part of caching is not storing answers, it's knowing when they are out
of date. We use "version numbers" for that:

- Each group of data has a version, e.g. the menu of branch 7: "v:menu:7" = 3.
- Cached answers include it in their key: "...menu:7:v3:page=1".
- When a dish of branch 7 changes, the version goes up to 4. From then on every
  request looks for "...v4..." keys, which don't exist yet, so it reads fresh data
  from PostgreSQL. The old v3 answers are never read again, and Redis deletes them
  when their time is up.

So we never have to find and delete old keys one by one.

The signals at the bottom raise the versions whenever a restaurant, branch or dish
is saved or deleted. Note: QuerySet.update() and bulk_create() don't send signals,
so code that uses them must call bump_*() itself.
"""

from django.core.cache import cache
from django.db import transaction
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from restaurants.models import Branch, MenuItem, Restaurant

# How long a cached answer is kept, in seconds. Versions make it safe to keep
# answers for a while: a change makes them unused straight away.
ANSWER_TIMEOUT = 10 * 60

RESTAURANTS = 'restaurants'  # the restaurant list and pages (with their branches)


def menu(branch_id):
    """The version name for one branch's menu."""
    return f'menu:{branch_id}'


def current_version(name):
    """The current version number of a group of data (1 if it never changed)."""
    cache.add(f'v:{name}', 1, timeout=None)  # add() only sets it if it's missing
    return cache.get(f'v:{name}', 1)


def bump(*names):
    """Raise the versions, so the cached answers for these groups stop being used."""
    for name in names:
        try:
            cache.incr(f'v:{name}')  # Redis INCR: one step, safe with many servers at once
        except ValueError:  # no version yet: nothing was cached, start at 2
            cache.set(f'v:{name}', 2, timeout=None)


def cached_answer(name, key_parts, make_answer):
    """Return the cached answer for this version and key, or make it and cache it.

    Returns (answer, was_cached).
    """
    key = f'answer:{name}:v{current_version(name)}:' + ':'.join(str(part) for part in key_parts)
    answer = cache.get(key)
    if answer is not None:
        return answer, True
    answer = make_answer()
    if answer is not None:  # None means "don't cache this" (e.g. an error)
        cache.set(key, answer, ANSWER_TIMEOUT)
    return answer, False


# ---------- clear the cache when the data changes ----------


def _after_commit(*names):
    # Wait until the change is saved for good. If we bumped now and the transaction
    # then rolled back, nothing would be wrong; but if a request read the old data
    # between our bump and the commit, it would cache old data under the new version.
    transaction.on_commit(lambda: bump(*names))


@receiver([post_save, post_delete], sender=Restaurant)
def restaurant_changed(sender, instance, **kwargs):
    # Its name or status shows in the list, and a closed restaurant's menus are hidden.
    branch_ids = list(Branch.objects.filter(restaurant_id=instance.pk).values_list('pk', flat=True))
    _after_commit(RESTAURANTS, *[menu(branch_id) for branch_id in branch_ids])


@receiver([post_save, post_delete], sender=Branch)
def branch_changed(sender, instance, **kwargs):
    _after_commit(RESTAURANTS, menu(instance.pk))  # branches are listed inside restaurants


@receiver([post_save, post_delete], sender=MenuItem)
def menu_item_changed(sender, instance, **kwargs):
    _after_commit(menu(instance.branch_id))
