"""What each kind of user sees on the home page.

Someone can have more than one role (an owner who also orders food). The
home page shows the dashboard of their "main" role, picked in this order:
admin, restaurant owner, restaurant staff, rider, customer.
"""

from django.db.models import Count, Q
from django.utils import timezone

from core.ownership import roles_of
from orders.models import Order
from restaurants.models import Restaurant, RestaurantStaff

from .models import Rider, Role
from orders.workflow import available_orders

# Orders that still need someone to do something.
ACTIVE_STATUSES = [
    Order.Status.PLACED, Order.Status.ACCEPTED, Order.Status.ASSIGNED, Order.Status.PICKED_UP,
]

# role -> (template, function that builds the page's data)
DASHBOARDS = {}


def dashboard(role_name, template):
    def register(build):
        DASHBOARDS[role_name] = (template, build)
        return build
    return register


def main_role(user):
    if not user.is_authenticated:
        return None
    roles = roles_of(user)
    if user.is_superuser:
        return Role.ADMIN
    for role_name in (Role.ADMIN, Role.RESTAURANT_OWNER, Role.RESTAURANT_STAFF, Role.RIDER, Role.CUSTOMER):
        if role_name in roles:
            return role_name
    return None


def _start_of_today():
    return timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)


def _order_list(queryset, limit=8):
    return list(queryset.select_related('customer', 'branch__restaurant').order_by('-placed_at')[:limit])


@dashboard(Role.CUSTOMER, 'customer/home.html')
def customer_home(user):
    from restaurants.browse import deliverable_branches

    wallet = getattr(user, 'wallet', None)  # older accounts may not have one yet
    my_orders = Order.objects.filter(customer=user)
    address = user.addresses.filter(is_default=True).first()
    return {
        'wallet_balance': wallet.balance if wallet else 0,
        'default_address': address,
        'address_count': user.addresses.count(),
        'active_orders': _order_list(my_orders.filter(status__in=ACTIVE_STATUSES), limit=5),
        'recent_orders': _order_list(my_orders.exclude(status__in=ACTIVE_STATUSES), limit=5),
        # Branches that deliver to the default address (all open ones if there's no address yet).
        'branches': deliverable_branches(address)[:6],
    }


@dashboard(Role.RIDER, 'rider/home.html')
def rider_home(user):
    rider = Rider.objects.filter(user=user).first()
    if rider is None:
        return {'rider': None}
    deliveries = Order.objects.filter(rider=rider)
    active_deliveries = _order_list(
        deliveries.filter(status__in=[Order.Status.ASSIGNED, Order.Status.PICKED_UP])
    )
    can_take_orders = rider.is_online and not active_deliveries
    return {
        'rider': rider,
        'is_verified': rider.verification_status == Rider.VerificationStatus.VERIFIED,
        'active_deliveries': active_deliveries,
        'can_take_orders': can_take_orders,
        'available_orders': available_orders()[:20] if can_take_orders else [],
        'delivered_today': deliveries.filter(
            status=Order.Status.DELIVERED, delivered_at__gte=_start_of_today()
        ).count(),
        'delivered_total': deliveries.filter(status=Order.Status.DELIVERED).count(),
    }


@dashboard(Role.RESTAURANT_STAFF, 'staff/home.html')
def staff_home(user):
    rows = RestaurantStaff.objects.filter(user=user).select_related('branch__restaurant').order_by('branch_id')
    branch_ids = [row.branch_id for row in rows]
    branch_orders = Order.objects.filter(branch_id__in=branch_ids)
    counts = branch_orders.filter(status__in=ACTIVE_STATUSES).aggregate(
        **{status: Count('pk', filter=Q(status=status)) for status in ACTIVE_STATUSES}
    )
    return {
        'branches': [row.branch for row in rows],
        'counts': counts,
        'active_orders': _order_list(branch_orders.filter(status__in=ACTIVE_STATUSES), limit=10),
    }


@dashboard(Role.RESTAURANT_OWNER, 'owner/home.html')
def owner_home(user):
    restaurants = (
        Restaurant.objects.filter(owner=user)
        .annotate(branch_count=Count('branches', distinct=True), staff_count=Count('branches__staff', distinct=True))
        .order_by('name')
    )
    my_orders = Order.objects.filter(branch__restaurant__owner=user)
    return {
        'restaurants': restaurants,
        'orders_today': my_orders.filter(placed_at__gte=_start_of_today()).count(),
        'waiting_count': my_orders.filter(status=Order.Status.PLACED).count(),
        'active_count': my_orders.filter(status__in=ACTIVE_STATUSES).count(),
        'active_orders': _order_list(my_orders.filter(status__in=ACTIVE_STATUSES), limit=10),
    }


@dashboard(Role.ADMIN, 'admin_home.html')
def admin_home(user):
    from accounts.models import User

    return {
        'user_count': User.objects.count(),
        'restaurant_count': Restaurant.objects.count(),
        'pending_riders': Rider.objects.filter(verification_status=Rider.VerificationStatus.PENDING).count(),
        'active_count': Order.objects.filter(status__in=ACTIVE_STATUSES).count(),
    }

