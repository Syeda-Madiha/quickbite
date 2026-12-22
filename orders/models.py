from django.conf import settings
from django.db import models

from core.fields import ShortTextField


class Order(models.Model):
    class Status(models.TextChoices):
        PLACED = 'placed', 'Placed'
        ACCEPTED = 'accepted', 'Accepted'
        PREPARING = 'preparing', 'Preparing'
        READY = 'ready', 'Ready for pickup'
        PICKED_UP = 'picked_up', 'Picked up'
        DELIVERED = 'delivered', 'Delivered'
        REJECTED = 'rejected', 'Rejected'
        CANCELLED = 'cancelled', 'Cancelled'

    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='orders')
    branch = models.ForeignKey('restaurants.Branch', on_delete=models.PROTECT, related_name='orders')
    rider = models.ForeignKey(
        'accounts.Rider', on_delete=models.SET_NULL, null=True, blank=True, related_name='deliveries'
    )
    status = ShortTextField(choices=Status.choices, default=Status.PLACED)
    subtotal = models.DecimalField(max_digits=12, decimal_places=2)
    delivery_fee = models.DecimalField(max_digits=12, decimal_places=2)
    tax = models.DecimalField(max_digits=12, decimal_places=2)
    total = models.DecimalField(max_digits=12, decimal_places=2)
    # The restaurant's commission worked out at checkout, so it stays right
    # even if the restaurant's commission_rate changes later.
    commission_amount = models.DecimalField(max_digits=12, decimal_places=2)
    # A copy of the address at the moment of ordering, so the order stays right
    # even if the customer later edits or deletes that address.
    delivery_address = models.JSONField()
    # What the customer tells the rider, for example "ring the bell twice".
    delivery_notes = models.TextField(null=True, blank=True)
    # Filled in as the delivery moves along. Empty until that step happens.
    assigned_at = models.DateTimeField(null=True, blank=True)
    picked_up_at = models.DateTimeField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    placed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'orders'
        ordering = ['-placed_at']

    def __str__(self):
        return f'Order #{self.pk} ({self.status})'


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items')
    menu_item = models.ForeignKey('restaurants.MenuItem', on_delete=models.PROTECT, related_name='order_items')
    item_name = ShortTextField()
    unit_price = models.DecimalField(max_digits=12, decimal_places=2)
    quantity = models.PositiveIntegerField(default=1)
    line_total = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        db_table = 'order_items'

    def __str__(self):
        return f'{self.quantity} x {self.item_name}'


class OrderStatusHistory(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='status_history')
    status = ShortTextField(choices=Order.Status.choices)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+',
        db_column='changed_by',  # the ERD names this column changed_by, not changed_by_id
    )
    changed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'order_status_history'
        verbose_name_plural = 'order status history'
        ordering = ['changed_at']

    def __str__(self):
        return f'Order #{self.order_id}: {self.status}'
