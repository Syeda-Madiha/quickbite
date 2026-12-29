"""Object-level permissions: WHICH rows a user may see or change.

Role permissions (accounts/roles.py) answer "may this user change menu items
at all?". The rules here answer "which menu items?", from how the user is
connected to the data: the owner of a restaurant, staff at a branch, the
customer who placed an order, the rider delivering it.

There are two ways to use them, and both use the same rules, so a list page
and a detail page can never disagree:

    # One object, e.g. before showing an edit form:
    user.has_perm('restaurants.change_menuitem', menu_item)    # True / False

    # A list, e.g. "my orders":
    only_allowed(Order.objects.all(), user)                    # only the rows they may see
    only_allowed(MenuItem.objects.all(), user, 'change')       # only the rows they may edit

A user gets an object permission only if BOTH are true:
  1. their role has the model permission (accounts/roles.py), and
  2. a rule below connects them to that row.
A model with no rule here is closed to everyone except admins (safe default).
"""

from django.db.models import Q

from accounts.models import Role

# A rule can return EVERYONE (all rows), a Q (only matching rows), or None (no rows).
EVERYONE = Q()


def roles_of(user):
    """The names of the user's roles. Remembered on the user object, so it's one query per request."""
    if not hasattr(user, '_role_names'):
        user._role_names = set(user.groups.values_list('name', flat=True))
    return user._role_names


# ---------- the rules, one per model ----------
# Each one gets (user, their role names, action) and returns which rows match.
# action is 'view', 'add', 'change' or 'delete', taken from the permission name.

def _restaurant(user, roles, action):
    if action == 'view':
        return EVERYONE  # anyone may browse restaurants
    if Role.RESTAURANT_OWNER in roles:
        return Q(owner=user)
    return None


def _branch(user, roles, action):
    if action == 'view':
        return EVERYONE
    if Role.RESTAURANT_OWNER in roles:
        return Q(restaurant__owner=user)
    return None


def _menu_item(user, roles, action):
    if action == 'view':
        return EVERYONE  # menus are public
    if Role.RESTAURANT_OWNER in roles:
        return Q(branch__restaurant__owner=user)
    return None


def _restaurant_staff(user, roles, action):
    rule = None
    if Role.RESTAURANT_OWNER in roles:
        rule = Q(branch__restaurant__owner=user)  # owners manage their own staff
    if action == 'view':
        rule = rule | Q(user=user) if rule else Q(user=user)  # anyone may see their own staff rows
    return rule


def _orders(user, roles, prefix=''):
    """Who is connected to an order. prefix='order__' reuses this for OrderItem and OrderStatusHistory.

    Only the connections that match the user's roles are added. That keeps the
    database query small: a customer's "my orders" only looks at customer_id.
    """
    connections = {
        Role.CUSTOMER: Q(**{f'{prefix}customer': user}),
        Role.RESTAURANT_OWNER: Q(**{f'{prefix}branch__restaurant__owner': user}),
        Role.RESTAURANT_STAFF: Q(**{f'{prefix}branch__staff__user': user}),
        Role.RIDER: Q(**{f'{prefix}rider__user': user}),
    }
    rule = None
    for role_name, connection in connections.items():
        if role_name in roles:
            rule = connection if rule is None else rule | connection
    return rule


def _order(user, roles, action):
    return _orders(user, roles)


def _order_child(user, roles, action):
    return _orders(user, roles, prefix='order__')


def _payout(user, roles, action):
    rule = None
    if Role.RIDER in roles:
        rule = Q(rider__user=user)
    if Role.RESTAURANT_OWNER in roles:
        rule = rule | Q(restaurant__owner=user) if rule else Q(restaurant__owner=user)
    return rule


# Which rule applies to which model ('<app>.<model name>').
RULES = {
    'restaurants.restaurant': _restaurant,
    'restaurants.branch': _branch,
    'restaurants.menuitem': _menu_item,
    'restaurants.restaurantstaff': _restaurant_staff,
    'orders.order': _order,
    'orders.orderitem': _order_child,
    'orders.orderstatushistory': _order_child,
    'payments.payout': _payout,
    # These belong to exactly one user, whatever their role.
    'accounts.address': lambda user, roles, action: Q(user=user),
    'accounts.rider': lambda user, roles, action: Q(user=user),
    'payments.wallet': lambda user, roles, action: Q(customer=user),
    'payments.wallettransaction': lambda user, roles, action: Q(wallet__customer=user),
    'payments.riderdeposit': lambda user, roles, action: Q(rider__user=user),
}


def rule_for(user, model, action):
    """Which rows of `model` this user may `action`: EVERYONE, a Q, or None."""
    if user.is_superuser or Role.ADMIN in roles_of(user):
        return EVERYONE
    rule = RULES.get(model._meta.label_lower)
    return rule(user, roles_of(user), action) if rule else None


def only_allowed(queryset, user, action='view'):
    """Narrow a queryset down to the rows `user` may `action`."""
    model = queryset.model
    if not user.has_perm(f'{model._meta.app_label}.{action}_{model._meta.model_name}'):
        return queryset.none()  # their role can't do this to any row
    rule = rule_for(user, model, action)
    if rule is None:
        return queryset.none()
    if rule == EVERYONE:
        return queryset
    # pk__in (a subquery) instead of filter(rule): a rule that follows a one-to-many
    # link (e.g. a branch with several staff) would otherwise list a row twice.
    return queryset.filter(pk__in=model._default_manager.filter(rule).values('pk'))
