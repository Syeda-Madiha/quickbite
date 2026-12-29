"""The database side of browsing: which branches a customer can order from.

Used by the restaurants page (when there's no search, or Elasticsearch is
down) and by the customer's home page.
"""

from django.contrib.gis.geos import Point
from django.db.models import Exists, F, OuterRef, Q

from .models import Branch, MenuItem, Restaurant


def default_address(user):
    """The customer's default delivery address, or None (visitors, other roles, no address yet)."""
    if not user.is_authenticated:
        return None
    return user.addresses.filter(is_default=True).first()


def deliverable_branches(address, search=''):
    """Branches of open restaurants, A to Z.

    With an address: only branches whose delivery radius reaches it.
    With search text: only branches whose restaurant name or a live dish contains it.
    """
    branches = Branch.objects.filter(restaurant__status=Restaurant.Status.ACTIVE).select_related('restaurant')

    if search:
        dishes = MenuItem.objects.filter(
            branch=OuterRef('pk'), name__icontains=search, is_available=True, deleted_at__isnull=True,
        )
        branches = branches.filter(Q(restaurant__name__icontains=search) | Exists(dishes))

    if address:
        # PostGIS: is the address within this branch's delivery radius (in metres)?
        home = Point(float(address.lng), float(address.lat), srid=4326)
        branches = branches.filter(location__dwithin=(home, F('delivery_radius')))

    return branches.order_by('restaurant__name', 'id')
