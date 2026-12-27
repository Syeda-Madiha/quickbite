from django.contrib import admin

from .models import Payout, RiderDeposit, Wallet, WalletTransaction


@admin.register(Wallet)
class WalletAdmin(admin.ModelAdmin):
    list_display = ('id', 'customer', 'balance', 'currency', 'status')
    list_filter = ('status',)


@admin.register(WalletTransaction)
class WalletTransactionAdmin(admin.ModelAdmin):
    list_display = ('id', 'wallet', 'type', 'amount', 'balance_after', 'created_at')
    list_filter = ('type',)


@admin.register(Payout)
class PayoutAdmin(admin.ModelAdmin):
    list_display = ('id', 'rider', 'restaurant', 'period_start', 'period_end', 'net_amount', 'status')
    list_filter = ('status',)


@admin.register(RiderDeposit)
class RiderDepositAdmin(admin.ModelAdmin):
    list_display = ('id', 'rider', 'amount', 'received_by', 'payout', 'deposited_at')
