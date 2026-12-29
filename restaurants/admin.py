from django.contrib import admin
from django.contrib.gis.admin import GISModelAdmin

from .models import Branch, MenuItem, Restaurant, RestaurantStaff


@admin.register(Restaurant)
class RestaurantAdmin(admin.ModelAdmin):
    list_display = ('name', 'owner', 'status', 'onboarded_by')
    list_filter = ('status',)
    list_select_related = ('owner', 'onboarded_by')
    # With a lot of users, a dropdown listing all of them makes this form freeze.
    # These fields show an id box with a search button instead.
    raw_id_fields = ('owner', 'onboarded_by')


@admin.register(Branch)
class BranchAdmin(GISModelAdmin):
    list_display = ('restaurant', 'address', 'is_accepting_orders', 'opens_at', 'closes_at')
    list_filter = ('is_accepting_orders',)
    list_select_related = ('restaurant',)
    raw_id_fields = ('restaurant',)
    # Where the map opens (Lahore). Click on the map to set the location.
    gis_widget_kwargs = {'attrs': {'default_lon': 74.35, 'default_lat': 31.52, 'default_zoom': 11}}


@admin.register(MenuItem)
class MenuItemAdmin(admin.ModelAdmin):
    list_display = ('name', 'branch', 'price', 'is_available', 'deleted_at')
    list_filter = ('is_available',)
    list_select_related = ('branch__restaurant',)
    raw_id_fields = ('branch',)


@admin.register(RestaurantStaff)
class RestaurantStaffAdmin(admin.ModelAdmin):
    list_display = ('user', 'branch')
    list_select_related = ('user', 'branch__restaurant')
    raw_id_fields = ('user', 'branch')
