from core.ownership import roles_of

from .home import main_role
from .models import Role


def navigation(request):
    """Adds what the header menu in base.html needs to every template:

    main_role    the role whose dashboard the user sees (accounts/home.py)
    is_customer  shows Addresses and the Cart
    cart_count   how many dishes are in the cart, read from the session (no database query)
    """
    cart = getattr(request, 'session', {}).get('cart') or {}
    cart_count = sum((cart.get('items') or {}).values())
    user = getattr(request, 'user', None)
    if user is None or not user.is_authenticated:
        return {'main_role': None, 'is_customer': False, 'cart_count': cart_count}
    return {'main_role': main_role(user), 'is_customer': Role.CUSTOMER in roles_of(user), 'cart_count': cart_count}
