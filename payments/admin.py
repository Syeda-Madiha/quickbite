from django.contrib import admin

from .models import Payment, Wallet, WalletTransaction


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ('id', 'order', 'method', 'amount', 'status', 'created_at')
    list_filter = ('method', 'status')


@admin.register(Wallet)
class WalletAdmin(admin.ModelAdmin):
    list_display = ('id', 'customer', 'rider', 'restaurant', 'balance', 'currency', 'status')
    list_filter = ('status',)


@admin.register(WalletTransaction)
class WalletTransactionAdmin(admin.ModelAdmin):
    list_display = ('id', 'wallet', 'type', 'amount', 'balance_after', 'created_at')
    list_filter = ('type',)
