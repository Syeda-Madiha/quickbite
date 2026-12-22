from django.contrib import admin
from django.contrib.auth.admin import GroupAdmin, UserAdmin
from django.contrib.auth.models import Group
from django.contrib.gis.admin import GISModelAdmin

from .models import Address, Customer, Rider, Role, User

admin.site.unregister(Group)


@admin.register(Role)
class RoleAdmin(GroupAdmin):
    pass


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display = ('username', 'name', 'phone', 'email', 'status', 'is_staff')
    list_filter = ('status', 'is_staff', 'is_superuser', 'groups')
    search_fields = ('username', 'name', 'phone', 'email')
    ordering = ('username',)
    readonly_fields = ('created_at',)
    fieldsets = (
        (None, {'fields': ('username', 'password')}),
        ('Personal info', {'fields': ('name', 'phone', 'email')}),
        ('Permissions', {'fields': ('status', 'is_staff', 'is_superuser', 'groups', 'user_permissions')}),
        ('Dates', {'fields': ('created_at',)}),
    )
    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('username', 'name', 'phone', 'usable_password', 'password1', 'password2'),
        }),
    )


@admin.register(Address)
class AddressAdmin(GISModelAdmin):
    list_display = ('line1', 'city', 'label', 'user')
    # Where the map opens (Lahore). Click on the map to set the location.
    gis_widget_kwargs = {'attrs': {'default_lon': 74.35, 'default_lat': 31.52, 'default_zoom': 11}}


@admin.register(Rider)
class RiderAdmin(admin.ModelAdmin):
    list_display = ('user', 'vehicle_type', 'verification_status', 'is_online')
    list_filter = ('verification_status', 'is_online')


admin.site.register(Customer)
