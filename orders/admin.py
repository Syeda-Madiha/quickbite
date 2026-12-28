from django.contrib import admin

from .models import Order, OrderItem, OrderStatusHistory


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    raw_id_fields = ('menu_item',)


class OrderStatusHistoryInline(admin.TabularInline):
    model = OrderStatusHistory
    extra = 0
    readonly_fields = ('changed_at',)
    raw_id_fields = ('changed_by',)


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ('id', 'customer', 'branch', 'status', 'total', 'payment_method', 'payment_status', 'placed_at')
    list_filter = ('status', 'payment_method', 'payment_status')
    inlines = [OrderItemInline, OrderStatusHistoryInline]
    list_select_related = ('customer', 'branch__restaurant')
    # With a lot of users, a dropdown listing all of them makes this form freeze.
    # These fields show an id box with a search button instead.
    raw_id_fields = ('customer', 'branch', 'rider', 'rider_payout', 'restaurant_payout')
