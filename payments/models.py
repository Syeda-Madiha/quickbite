from django.conf import settings
from django.db import models

from core.fields import FixedCharField


class Wallet(models.Model):
    class Status(models.TextChoices):
        ACTIVE = 'active', 'Active'
        FROZEN = 'frozen', 'Frozen'

    # Only customers have a wallet. Riders and restaurants are paid through payouts.
    customer = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='wallet')
    balance = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    currency = FixedCharField(max_length=3, default='PKR')
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'wallets'
        constraints = [
            models.CheckConstraint(condition=models.Q(balance__gte=0), name='wallet_balance_not_negative'),
            models.CheckConstraint(
                condition=models.Q(status__in=['active', 'frozen']), name='wallet_status_is_defined'
            ),
        ]

    def __str__(self):
        return f'Wallet of {self.customer}: {self.balance} {self.currency}'


class WalletTransaction(models.Model):
    class Type(models.TextChoices):
        TOPUP = 'topup', 'Top-up'
        ORDER_PAYMENT = 'order_payment', 'Order payment'
        REFUND = 'refund', 'Refund'
        ADJUSTMENT = 'adjustment', 'Adjustment'

    # No index of its own: the two-column index below already starts with it.
    wallet = models.ForeignKey(Wallet, on_delete=models.PROTECT, related_name='transactions', db_index=False)
    type = models.CharField(max_length=30, choices=Type.choices)
    # Positive = money in, negative = money out.
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    balance_after = models.DecimalField(max_digits=12, decimal_places=2)
    order = models.ForeignKey(
        'orders.Order', on_delete=models.PROTECT, null=True, blank=True, related_name='wallet_transactions'
    )
    # The same key can never be saved twice, so a retried request can't move the money twice.
    idempotency_key = models.CharField(max_length=100, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'wallet_transactions'
        indexes = [
            models.Index(fields=['wallet', 'created_at'], name='wallet_tx_wallet_created_idx'),
        ]

    def __str__(self):
        return f'{self.type} {self.amount} on wallet #{self.wallet_id}'


class Payout(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        SETTLED = 'settled', 'Settled'

    # A payout is for one rider or for one restaurant. The other stays empty.
    rider = models.ForeignKey(
        'accounts.Rider', on_delete=models.PROTECT, null=True, blank=True, related_name='payouts'
    )
    restaurant = models.ForeignKey(
        'restaurants.Restaurant', on_delete=models.PROTECT, null=True, blank=True, related_name='payouts'
    )
    period_start = models.DateField()
    period_end = models.DateField()
    earned_amount = models.DecimalField(max_digits=12, decimal_places=2)
    # Cash and transfers the rider received from customers. 0 for restaurants.
    collected_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    # Money the rider already handed in.
    deposited_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    # earned - collected + deposited. Negative = the rider owes the platform.
    net_amount = models.DecimalField(max_digits=12, decimal_places=2)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    settled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name='+',
        db_column='settled_by',  # the ERD names this column settled_by, not settled_by_id
    )
    settled_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'payouts'
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(rider__isnull=False, restaurant__isnull=True)
                    | models.Q(rider__isnull=True, restaurant__isnull=False)
                ),
                name='payout_has_exactly_one_payee',
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=['pending', 'settled']), name='payout_status_is_defined'
            ),
        ]

    def __str__(self):
        payee = self.rider or self.restaurant
        return f'Payout to {payee}: {self.net_amount} ({self.period_start} to {self.period_end})'


class RiderDeposit(models.Model):
    rider = models.ForeignKey('accounts.Rider', on_delete=models.PROTECT, related_name='deposits')
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    received_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+',
        db_column='received_by',  # the ERD names this column received_by, not received_by_id
    )
    # Empty until this deposit is counted in a weekly payout.
    payout = models.ForeignKey(
        Payout, on_delete=models.PROTECT, null=True, blank=True, related_name='deposits'
    )
    deposited_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'rider_deposits'

    def __str__(self):
        return f'{self.amount} from {self.rider}'
