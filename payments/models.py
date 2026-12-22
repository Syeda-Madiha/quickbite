from django.conf import settings
from django.db import models

from core.fields import FixedCharField, ShortTextField


class Payment(models.Model):
    class Method(models.TextChoices):
        CASH = 'cash', 'Cash on delivery'
        CARD = 'card', 'Card'
        WALLET = 'wallet', 'Wallet'

    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        PAID = 'paid', 'Paid'
        FAILED = 'failed', 'Failed'
        REFUNDED = 'refunded', 'Refunded'

    order = models.ForeignKey('orders.Order', on_delete=models.PROTECT, related_name='payments')
    method = ShortTextField(choices=Method.choices)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    status = ShortTextField(choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'payments'
        constraints = [
            # The database itself refuses a method that is not in the list above.
            models.CheckConstraint(
                condition=models.Q(method__in=['cash', 'card', 'wallet']), name='payment_method_is_defined'
            ),
        ]

    def __str__(self):
        return f'{self.amount} by {self.method} for order #{self.order_id}'


class Wallet(models.Model):
    class Status(models.TextChoices):
        ACTIVE = 'active', 'Active'
        FROZEN = 'frozen', 'Frozen'

    # A wallet belongs to one customer or to one restaurant. The other stays empty.
    # Riders have no wallet.
    customer = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name='wallet'
    )
    restaurant = models.OneToOneField(
        'restaurants.Restaurant', on_delete=models.PROTECT, null=True, blank=True, related_name='wallet'
    )
    balance = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    currency = FixedCharField(max_length=3, default='PKR')
    status = ShortTextField(choices=Status.choices, default=Status.ACTIVE)

    class Meta:
        db_table = 'wallets'
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(customer__isnull=False, restaurant__isnull=True)
                    | models.Q(customer__isnull=True, restaurant__isnull=False)
                ),
                name='wallet_has_exactly_one_owner',
            ),
        ]

    def __str__(self):
        owner = self.customer or self.restaurant
        return f'Wallet of {owner}: {self.balance} {self.currency}'


class WalletTransaction(models.Model):
    class Type(models.TextChoices):
        CREDIT = 'credit', 'Credit (money in)'
        DEBIT = 'debit', 'Debit (money out)'

    wallet = models.ForeignKey(Wallet, on_delete=models.PROTECT, related_name='transactions')
    type = ShortTextField(choices=Type.choices)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    balance_after = models.DecimalField(max_digits=12, decimal_places=2)
    payment = models.ForeignKey(
        Payment, on_delete=models.PROTECT, null=True, blank=True, related_name='wallet_transactions'
    )
    order = models.ForeignKey(
        'orders.Order', on_delete=models.PROTECT, null=True, blank=True, related_name='wallet_transactions'
    )
    # The same key can never be saved twice, so a retried request can't move the money twice.
    idempotency_key = ShortTextField(unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'wallet_transactions'

    def __str__(self):
        return f'{self.type} {self.amount} on wallet #{self.wallet_id}'
