from decimal import Decimal, ROUND_HALF_UP

from django.utils import timezone

from accounts.models import User
from payments.models import Wallet, WalletTransaction
from restaurants.models import Branch
from .models import Order, OrderItem, OrderStatusHistory
from django.db import transaction
from django.contrib.gis.geos import Point
from django.contrib.gis.db.models.functions import Distance
from datetime import timedelta
from django.conf import settings

class OrderError(Exception):
    """Raised when an order can't be placed. The message is shown to the customer."""

def normalize_amount(amount):
    return amount.quantize(Decimal('0.01'), ROUND_HALF_UP)

def calculate_totals(line_items):
    subtotal = sum((line['total'] for line in line_items), Decimal('0'))
    delivery_fee = settings.DELIVERY_FEE
    tax = normalize_amount(subtotal * settings.TAX_RATE)
    return {'subtotal': subtotal, 'delivery_fee': delivery_fee, 'tax': tax, 'total': subtotal + delivery_fee + tax}

def calculate_prep_time(line_items):
    return max(line['item'].prep_minutes for line in line_items)

def split_earnings(totals):
    total_earning = totals['subtotal'] + totals['delivery_fee']
    rider = normalize_amount(total_earning * settings.RIDER_SHARE)
    platform = normalize_amount(total_earning * settings.PLATFORM_SHARE)
    # The restaurant gets what is left, so the three always add up exactly.
    return {'rider_earning': rider, 'commission_amount': platform, 'restaurant_earning': total_earning - rider - platform}


@transaction.atomic
def place_order(*, customer, branch, line_items, address, payment_method, delivery_notes='', idempotency_key):
    User.objects.select_for_update().get(pk=customer.pk)
    existing = Order.objects.filter(customer=customer, idempotency_key=idempotency_key).first()
    if existing:
        return existing
    if not line_items:
        raise OrderError('Your cart is empty.')
    if not branch.is_open:
        raise OrderError('This restaurant is closed right now.')

    home = Point(float(address.lng), float(address.lat), srid=4326)
    distance = Branch.objects.annotate(distance=Distance('location', home)).get(pk=branch.pk).distance
    # distance.m checks the distance in meters since we are storing the radius in meters
    if distance.m > branch.delivery_radius:
        raise OrderError("This restaurant doesn't deliver to that address.")

    totals = calculate_totals(line_items)
    prep_minutes = calculate_prep_time(line_items)
    travel_minutes = distance.km / settings.RIDER_SPEED_KMH * 60

    order = Order.objects.create(
        customer=customer,
        branch=branch,
        payment_method=payment_method,
        delivery_address={
            'label': address.label, 'line1': address.line1, 'city': address.city,
            'lat': float(address.lat), 'lng': float(address.lng),
        },
        delivery_notes=delivery_notes or None,
        estimated_delivery_at=timezone.now() + timedelta(minutes=prep_minutes + travel_minutes + 5),
        idempotency_key=idempotency_key,
        **totals,
        **split_earnings(totals),
    )

    order_items = [OrderItem(
        order=order, menu_item=line_item['item'], item_name=line_item['item'].name,
        unit_price=line_item['item'].price, quantity=line_item['quantity'], line_total=line_item['total'],
    ) for line_item in line_items]


    OrderItem.objects.bulk_create(order_items)

    OrderStatusHistory.objects.create(order=order, status=order.status, changed_by=customer)

    if payment_method == Order.PaymentMethod.WALLET:
        pay_from_wallet(order)
    return order

def pay_from_wallet(order):
    # Lock the wallet, so two orders can't spend the same money.
    wallet = Wallet.objects.select_for_update().filter(customer=order.customer, status='active').first()
    if wallet is None or wallet.balance < order.total:
        raise OrderError("You don't have enough money in your wallet.")

    wallet.balance -= order.total
    wallet.save()
    WalletTransaction.objects.create(
        wallet=wallet, type=WalletTransaction.Type.ORDER_PAYMENT, amount=-order.total,
        balance_after=wallet.balance, order=order, idempotency_key=f'order:{order.pk}:customer-payment',
    )
    order.payment_status = Order.PaymentStatus.PAID
    order.paid_at = timezone.now()
    order.save()

def refund_to_wallet(order):
    # Lock the wallet, so its balance can't change while we add to it.
    wallet = Wallet.objects.select_for_update().get(customer=order.customer)
    wallet.balance += order.total
    wallet.save()
    WalletTransaction.objects.create(
        wallet=wallet, type=WalletTransaction.Type.REFUND, amount=order.total,
        balance_after=wallet.balance, order=order, idempotency_key=f'order:{order.pk}:refund',
    )
    order.payment_status = Order.PaymentStatus.REFUNDED







