from django.conf import settings
from django.db import models


class Order(models.Model):
    class Status(models.TextChoices):
        PLACED = 'placed', 'Placed'
        ACCEPTED = 'accepted', 'Accepted'
        ASSIGNED = 'assigned', 'Assigned to a rider'
        PICKED_UP = 'picked_up', 'Picked up'
        DELIVERED = 'delivered', 'Delivered'
        REJECTED = 'rejected', 'Rejected'
        CANCELLED = 'cancelled', 'Cancelled'

    class PaymentMethod(models.TextChoices):
        CASH = 'cash', 'Cash on delivery'
        ONLINE_TRANSFER = 'online_transfer', 'Online transfer'
        WALLET = 'wallet', 'Wallet'

    class PaymentStatus(models.TextChoices):
        PENDING = 'pending', 'Pending'
        PAID = 'paid', 'Paid'
        FAILED = 'failed', 'Failed'
        REFUNDED = 'refunded', 'Refunded'

    # No index of their own: the two-column indexes below already start with them.
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='orders', db_index=False
    )
    branch = models.ForeignKey(
        'restaurants.Branch', on_delete=models.PROTECT, related_name='orders', db_index=False
    )
    rider = models.ForeignKey(
        'accounts.Rider', on_delete=models.SET_NULL, null=True, blank=True, related_name='deliveries'
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PLACED)
    subtotal = models.DecimalField(max_digits=12, decimal_places=2)
    delivery_fee = models.DecimalField(max_digits=12, decimal_places=2)
    tax = models.DecimalField(max_digits=12, decimal_places=2)
    total = models.DecimalField(max_digits=12, decimal_places=2)
    # How subtotal + delivery_fee is shared: 10% rider, 20% platform, the rest to the restaurant.
    # Worked out at checkout, so old orders stay right even if the percentages change later.
    rider_earning = models.DecimalField(max_digits=12, decimal_places=2)
    commission_amount = models.DecimalField(max_digits=12, decimal_places=2)
    restaurant_earning = models.DecimalField(max_digits=12, decimal_places=2)
    payment_method = models.CharField(max_length=20, choices=PaymentMethod.choices)
    payment_status = models.CharField(
        max_length=20, choices=PaymentStatus.choices, default=PaymentStatus.PENDING
    )
    paid_at = models.DateTimeField(null=True, blank=True)
    # A copy of the address at the moment of ordering, so the order stays right
    # even if the customer later edits or deletes that address.
    delivery_address = models.JSONField()
    # The weekly payouts that settled this order. Empty until then.
    rider_payout = models.ForeignKey(
        'payments.Payout', on_delete=models.PROTECT, null=True, blank=True, related_name='rider_orders'
    )
    restaurant_payout = models.ForeignKey(
        'payments.Payout', on_delete=models.PROTECT, null=True, blank=True, related_name='restaurant_orders'
    )
    placed_at = models.DateTimeField(auto_now_add=True)
    estimated_delivery_at = models.DateTimeField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    # What the customer tells the rider, for example "ring the bell twice".
    delivery_notes = models.CharField(max_length=100, null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)
    idempotency_key = models.UUIDField(unique=True, null=True, blank=True)
    
    class Meta:
        db_table = 'orders'
        ordering = ['-placed_at']
        # A permission of our own, next to Django's add/change/delete/view.
        # Customers may cancel their order, but must not get change_order
        # (that would mean editing the total too).
        permissions = [('cancel_order', 'Can cancel an order')]
        indexes = [
            models.Index(fields=['customer', 'placed_at'], name='orders_customer_placed_idx'),
            models.Index(fields=['branch', 'status'], name='orders_branch_status_idx'),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(status__in=[
                    'placed', 'accepted', 'assigned', 'picked_up', 'delivered', 'rejected', 'cancelled',
                ]),
                name='order_status_is_defined',
            ),
            models.CheckConstraint(
                condition=models.Q(payment_method__in=['cash', 'online_transfer', 'wallet']),
                name='order_payment_method_is_defined',
            ),
            models.CheckConstraint(
                condition=models.Q(payment_status__in=['pending', 'paid', 'failed', 'refunded']),
                name='order_payment_status_is_defined',
            ),
        ]

    def __str__(self):
        return f'Order #{self.pk} ({self.status})'


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items')
    menu_item = models.ForeignKey('restaurants.MenuItem', on_delete=models.PROTECT, related_name='order_items')
    item_name = models.CharField(max_length=150)
    unit_price = models.DecimalField(max_digits=12, decimal_places=2)
    quantity = models.PositiveIntegerField(default=1)
    line_total = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        db_table = 'order_items'

    def __str__(self):
        return f'{self.quantity} x {self.item_name}'


class OrderStatusHistory(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='status_history')
    status = models.CharField(max_length=20, choices=Order.Status.choices)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+',
        db_column='changed_by',  # the ERD names this column changed_by, not changed_by_id
    )
    changed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'order_status_history'
        verbose_name_plural = 'order status history'
        ordering = ['changed_at']
        constraints = [
            models.CheckConstraint(
                condition=models.Q(status__in=[
                    'placed', 'accepted', 'assigned', 'picked_up', 'delivered', 'rejected', 'cancelled',
                ]),
                name='order_history_status_is_defined',
            ),
        ]

    def __str__(self):
        return f'Order #{self.order_id}: {self.status}'
