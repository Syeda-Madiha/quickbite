from django.contrib import admin

from .models import Payout, RiderDeposit, Wallet, WalletTransaction


@admin.register(Wallet)
class WalletAdmin(admin.ModelAdmin):
    list_display = ('id', 'customer', 'balance', 'currency', 'status')
    list_filter = ('status',)
    list_select_related = ('customer',)
    # With a lot of users, a dropdown listing all of them makes this form freeze.
    # These fields show an id box with a search button instead.
    raw_id_fields = ('customer',)


@admin.register(WalletTransaction)
class WalletTransactionAdmin(admin.ModelAdmin):
    list_display = ('id', 'wallet', 'type', 'amount', 'balance_after', 'created_at')
    list_filter = ('type',)
    list_select_related = ('wallet__customer',)
    raw_id_fields = ('wallet', 'order')


@admin.register(Payout)
class PayoutAdmin(admin.ModelAdmin):
    list_display = ('id', 'rider', 'restaurant', 'period_start', 'period_end', 'net_amount', 'status')
    list_filter = ('status',)
    list_select_related = ('rider__user', 'restaurant')
    raw_id_fields = ('rider', 'restaurant', 'settled_by')


@admin.register(RiderDeposit)
class RiderDepositAdmin(admin.ModelAdmin):
    list_display = ('id', 'rider', 'amount', 'received_by', 'payout', 'deposited_at')
    list_select_related = ('rider__user', 'received_by', 'payout__rider__user', 'payout__restaurant')
    raw_id_fields = ('rider', 'received_by', 'payout')
