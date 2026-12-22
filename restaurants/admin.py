from django.contrib import admin

from .models import Branch, MenuItem, Restaurant, RestaurantStaff


@admin.register(Restaurant)
class RestaurantAdmin(admin.ModelAdmin):
    list_display = ('name', 'status', 'commission_rate')
    list_filter = ('status',)


@admin.register(Branch)
class BranchAdmin(admin.ModelAdmin):
    list_display = ('restaurant', 'address', 'delivery_fee', 'is_accepting_orders', 'opens_at', 'closes_at')
    list_filter = ('is_accepting_orders',)


@admin.register(MenuItem)
class MenuItemAdmin(admin.ModelAdmin):
    list_display = ('name', 'branch', 'price', 'is_available', 'deleted_at')
    list_filter = ('is_available',)


@admin.register(RestaurantStaff)
class RestaurantStaffAdmin(admin.ModelAdmin):
    list_display = ('user', 'branch', 'role')
    list_filter = ('role',)
