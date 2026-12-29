"""Which permissions each role has.

This file is the single source of truth. After every `manage.py migrate`,
sync_role_permissions() makes each role's permissions in the database match
this table exactly, so every database (yours, a teammate's, the test
database) ends up the same.

To change what a role may do, edit this file and run `python manage.py migrate`.
Ticking boxes on a role in the admin works until the next migrate, which puts
the role back to what this file says.

These are MODEL-level permissions: "may change menu items" means "may change
menu items in general". Which ones (only your own restaurant's) is checked
separately, per object, in the views. That's the next step of Phase 5.

Permission names are "<app>.<action>_<model>", for example
"restaurants.change_menuitem". Django makes add, change, delete and view for
every model.
"""

from .models import Role

# The apps whose models the roles are about.
PROJECT_APPS = ['accounts', 'restaurants', 'orders', 'payments']

# Everyone who handles orders needs these: see orders and their items, see the
# status history, and add a status change (e.g. "preparing", "picked up").
_ORDER_HANDLING = [
    'orders.view_order', 'orders.change_order',
    'orders.view_orderitem',
    'orders.view_orderstatushistory', 'orders.add_orderstatushistory',
]

ROLE_PERMISSIONS = {
    Role.CUSTOMER: [
        # Browse restaurants and menus.
        'restaurants.view_restaurant', 'restaurants.view_branch', 'restaurants.view_menuitem',
        # Manage their own delivery addresses.
        'accounts.view_address', 'accounts.add_address', 'accounts.change_address', 'accounts.delete_address',
        # Place orders and follow them. (Not change: a customer can't edit an order's total.)
        'orders.add_order', 'orders.view_order', 'orders.view_orderitem', 'orders.view_orderstatushistory',
        # Cancel their own order while the restaurant hasn't accepted it (see orders/workflow.py).
        'orders.cancel_order',
        # See their wallet balance and history.
        'payments.view_wallet', 'payments.view_wallettransaction',
    ],
    Role.RESTAURANT_OWNER: [
        # Run the restaurant: details, branches, menu and who works there.
        'restaurants.view_restaurant', 'restaurants.change_restaurant',
        'restaurants.view_branch', 'restaurants.add_branch', 'restaurants.change_branch',
        'restaurants.view_menuitem', 'restaurants.add_menuitem', 'restaurants.change_menuitem',
        'restaurants.delete_menuitem',
        'restaurants.view_restaurantstaff', 'restaurants.add_restaurantstaff', 'restaurants.delete_restaurantstaff',
        *_ORDER_HANDLING,
        # See the money paid out to the restaurant.
        'payments.view_payout',
    ],
    Role.RESTAURANT_STAFF: [
        # See the restaurant and menu, but not change it (prices are the owner's call).
        'restaurants.view_restaurant', 'restaurants.view_branch', 'restaurants.view_menuitem',
        # Prepare orders and move them along.
        *_ORDER_HANDLING,
    ],
    Role.RIDER: [
        # Their own rider profile (vehicle, online/offline).
        'accounts.view_rider', 'accounts.change_rider',
        # Pick up and deliver orders.
        *_ORDER_HANDLING,
        # See their earnings and deposit.
        'payments.view_payout', 'payments.view_riderdeposit',
    ],
    # Role.ADMIN isn't listed: it gets every permission of PROJECT_APPS (see below).
}


def _find_permissions(names):
    from django.contrib.auth.models import Permission

    found = []
    for name in names:
        app_label, codename = name.split('.')
        try:
            found.append(Permission.objects.get(content_type__app_label=app_label, codename=codename))
        except Permission.DoesNotExist:
            # Most likely a typo in the table above. Fail loudly instead of quietly
            # giving the role fewer permissions than intended.
            raise LookupError(f'Unknown permission "{name}" in accounts/roles.py') from None
    return found


def _all_project_permissions():
    from django.contrib.auth.models import Permission

    permissions = Permission.objects.filter(content_type__app_label__in=PROJECT_APPS).select_related('content_type')
    # Skip leftover permissions of models that were deleted (e.g. accounts.Customer):
    # Django doesn't remove them by itself, and nobody needs them.
    return [permission for permission in permissions if permission.content_type.model_class() is not None]


def sync_role_permissions(**kwargs):
    """Make every role's permissions match ROLE_PERMISSIONS. Safe to run many times."""
    from django.apps import apps
    from django.contrib.auth.management import create_permissions

    # Django creates permissions after migrating, one app at a time. Make sure the
    # project apps' permissions exist before we hand them out.
    for app_label in PROJECT_APPS:
        create_permissions(apps.get_app_config(app_label), verbosity=0)

    for role_name, names in ROLE_PERMISSIONS.items():
        # set() replaces the role's permissions: adds the missing ones, removes extras.
        Role.objects.get(name=role_name).permissions.set(_find_permissions(names))
    Role.objects.get(name=Role.ADMIN).permissions.set(_all_project_permissions())
