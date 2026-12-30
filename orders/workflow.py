"""How an order moves from one status to the next, and who may move it.

    placed ──accept──> accepted ──(rider assigned)──> assigned ──pick up──> picked_up ──deliver──> delivered
      │                   │                              │
      ├──reject──> rejected                              │
      └──cancel──> cancelled <──── cancel (admin only) ──┘

Every allowed step is in TRANSITIONS below, with who may take it. Anything not
listed is refused, e.g. "delivered" straight from "placed", or going backwards.

Assigning a rider (accepted -> assigned) isn't a button here: it needs a rider to
be chosen. For now an admin does it in the Django admin; later it can become a
background job (Celery) that picks the nearest free rider.
"""

from django.db import transaction
from django.utils import timezone

from accounts.models import Role
from core.ownership import roles_of

from .models import Order, OrderStatusHistory
from .services import refund_to_wallet
from accounts.models import Rider, Role

S = Order.Status

# Who takes a step.
RESTAURANT = 'restaurant'  # the owner, or staff of the order's branch
CUSTOMER = 'customer'      # the customer who placed the order
RIDER = 'rider'            # the rider assigned to the order
ADMIN = 'admin'            # admins only

# (from status, to status) -> who may take that step.
TRANSITIONS = {
    (S.PLACED, S.ACCEPTED): RESTAURANT,
    (S.PLACED, S.REJECTED): RESTAURANT,
    (S.PLACED, S.CANCELLED): CUSTOMER,
    (S.ACCEPTED, S.CANCELLED): ADMIN,
    (S.ASSIGNED, S.CANCELLED): ADMIN,
    (S.ASSIGNED, S.PICKED_UP): RIDER,
    (S.PICKED_UP, S.DELIVERED): RIDER,
}

# The role permission each kind of person needs (from accounts/roles.py).
PERMISSION_NEEDED = {
    RESTAURANT: 'orders.change_order',
    RIDER: 'orders.change_order',
    CUSTOMER: 'orders.cancel_order',
}

# The words on the buttons.
BUTTON_LABELS = {
    S.ACCEPTED: 'Accept order',
    S.REJECTED: 'Reject order',
    S.CANCELLED: 'Cancel order',
    S.PICKED_UP: 'Mark as picked up',
    S.DELIVERED: 'Mark as delivered',
}


class StatusChangeError(Exception):
    """Raised when a status change isn't allowed."""


def _is_admin(user):
    return user.is_superuser or Role.ADMIN in roles_of(user)


def _is_connected(user, order, who):
    """Is `user` the right kind of person for this order?"""
    if who == RESTAURANT:
        return order.branch.restaurant.owner_id == user.pk or order.branch.staff.filter(user=user).exists()
    if who == CUSTOMER:
        return order.customer_id == user.pk
    if who == RIDER:
        return order.rider_id is not None and order.rider_id == user.pk  # a Rider's id is its user's id
    return False  # ADMIN steps: only admins, handled in can_change


def can_change(user, order, new_status):
    """May `user` move `order` to `new_status` right now?"""
    who = TRANSITIONS.get((order.status, new_status))
    if who is None or not user.is_active:
        return False  # not a step that exists from the current status
    if _is_admin(user):
        return True
    if who == ADMIN:
        return False
    # Like all our permissions: the role must allow it, AND the user must be connected to this order.
    return user.has_perm(PERMISSION_NEEDED[who]) and _is_connected(user, order, who)


def next_statuses(user, order):
    """The statuses `user` may move `order` to now: these become the buttons."""
    return [new for (old, new) in TRANSITIONS if old == order.status and can_change(user, order, new)]


@transaction.atomic
def change_status(order, new_status, user):
    """Move the order to `new_status` and record who did it. Returns the updated order."""
    # select_for_update locks this order's row until the transaction ends. If two
    # staff click "Accept" at the same moment, the second waits, then sees the
    # order is already accepted and is refused, instead of both succeeding.
    order = Order.objects.select_for_update().select_related('branch__restaurant').get(pk=order.pk)

    if not can_change(user, order, new_status):
        # .get(): new_status comes from the browser, so it may be anything, even
        # a status that doesn't exist. Show it as it was sent instead of crashing.
        label = dict(S.choices).get(new_status, new_status)
        raise StatusChangeError(
            f"This order is {order.get_status_display().lower()}; you can't change it to \"{label.lower()}\"."
        )

    order.status = new_status
    if new_status == S.DELIVERED:
        order.delivered_at = timezone.now()
        # Cash or online transfer: the rider has just collected the money.
        if order.payment_status == Order.PaymentStatus.PENDING:
            order.payment_status = Order.PaymentStatus.PAID
            order.paid_at = order.delivered_at
    elif new_status in (S.REJECTED, S.CANCELLED):
        # Only wallet orders are paid up front, so only they need a refund.
        if order.payment_method == Order.PaymentMethod.WALLET and order.payment_status == Order.PaymentStatus.PAID:
            refund_to_wallet(order)
    order.save(update_fields=['status', 'delivered_at', 'payment_status', 'paid_at', 'updated_at'])
    order.save(update_fields=['status', 'delivered_at', 'updated_at'])
    OrderStatusHistory.objects.create(order=order, status=new_status, changed_by=user)
    return order

def available_orders():
    return (
        Order.objects.filter(status=S.ACCEPTED, rider=None)
        .select_related('branch__restaurant')
        .order_by('placed_at')
    )

@transaction.atomic
def take_order(order_id, user):
    rider = Rider.objects.select_for_update().get(user=user)
    if rider.verification_status != Rider.VerificationStatus.VERIFIED or not rider.is_online:
        raise StatusChangeError('Go online first, then you can take orders.')
    if rider.deliveries.filter(status__in=[S.ASSIGNED, S.PICKED_UP]).exists():
        raise StatusChangeError('Finish your current delivery first.')

    # Lock the order. A second rider waits here, then finds it's no longer available.
    order = Order.objects.select_for_update().filter(pk=order_id, status=S.ACCEPTED, rider=None).first()
    if order is None:
        raise StatusChangeError('This order is no longer available.')

    order.rider = rider
    order.status = S.ASSIGNED
    order.save(update_fields=['rider', 'status', 'updated_at'])
    OrderStatusHistory.objects.create(order=order, status=order.status, changed_by=user)
    return order