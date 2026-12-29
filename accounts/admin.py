from django.contrib import admin
from django.contrib.auth.admin import GroupAdmin, UserAdmin
from django.contrib.auth.models import Group

from .models import Address, Rider, Role, User

admin.site.unregister(Group)


@admin.register(Role)
class RoleAdmin(GroupAdmin):
    pass


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display = ('name', 'phone', 'user_type', 'status', 'is_staff')
    list_filter = ('user_type', 'status', 'is_staff', 'is_superuser', 'groups')
    search_fields = ('name', 'phone', 'email')
    ordering = ('name',)
    readonly_fields = ('created_at', 'updated_at')
    fieldsets = (
        (None, {'fields': ('phone', 'password', 'user_type')}),
        ('Personal info', {'fields': ('name', 'email')}),
        ('Permissions', {'fields': ('status', 'is_staff', 'is_superuser', 'groups', 'user_permissions')}),
        ('Dates', {'fields': ('created_at', 'updated_at')}),
    )
    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('phone', 'user_type', 'name', 'usable_password', 'password1', 'password2'),
        }),
    )


@admin.register(Address)
class AddressAdmin(admin.ModelAdmin):
    list_display = ('line1', 'city', 'label', 'user', 'is_default')
    list_select_related = ('user',)
    # With a lot of users, a dropdown listing all of them makes this form freeze.
    # These fields show an id box with a search button instead.
    raw_id_fields = ('user',)


@admin.register(Rider)
class RiderAdmin(admin.ModelAdmin):
    list_display = ('user', 'vehicle_type', 'verification_status', 'is_online')
    list_filter = ('verification_status', 'is_online', 'vehicle_type')
    list_select_related = ('user',)
    raw_id_fields = ('user',)
    search_fields = ('user__name', 'user__phone', 'license_no')
    actions = ('verify', 'reject')

    # New riders sign up as "pending". An admin checks their licence, then
    # picks them in the list and runs one of these actions.
    @admin.action(description='Verify the selected riders')
    def verify(self, request, queryset):
        count = queryset.update(verification_status=Rider.VerificationStatus.VERIFIED)
        self.message_user(request, f'Verified {count} rider(s). They can go online now.')

    @admin.action(description='Reject the selected riders')
    def reject(self, request, queryset):
        # A rejected rider can't stay online.
        count = queryset.update(verification_status=Rider.VerificationStatus.REJECTED, is_online=False)
        self.message_user(request, f'Rejected {count} rider(s).')

