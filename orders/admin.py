from django.contrib import admin

from .models import Order, OrderItem, OrderStatusHistory


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0


class OrderStatusHistoryInline(admin.TabularInline):
    model = OrderStatusHistory
    extra = 0
    readonly_fields = ('changed_at',)


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ('id', 'customer', 'branch', 'status', 'total', 'payment_method', 'payment_status', 'placed_at')
    list_filter = ('status', 'payment_method', 'payment_status')
    inlines = [OrderItemInline, OrderStatusHistoryInline]
