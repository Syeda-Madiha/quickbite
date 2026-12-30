from restaurants.models import Branch, MenuItem, Restaurant

MAX_QUANTITY = 20

class CartError(Exception):
    """Raised when a dish can't be added. The message is shown to the customer."""

class Cart:
    def __init__(self, request):
        self.session = request.session
        self.data = self.session.get('cart', {'branch_id': None, 'items': {}})

    def save(self):
        self.session['cart'] = self.data

    def clear(self):
        self.session.pop('cart', None)
        self.data = {'branch_id': None, 'items': {}}

    def add(self, item):
        if not item.branch.is_open:
            raise CartError('This restaurant is closed right now.')
        if self.data['items'] and self.data['branch_id'] != item.branch_id:
            raise CartError('Your cart has dishes from another restaurant. Empty it first.')
        self.data['branch_id'] = item.branch_id
        self.set_quantity(item.pk, self.data['items'].get(str(item.pk), 0) + 1)

    def set_quantity(self, item_id, quantity):
        key = str(item_id)  # the session is saved as JSON, where keys are always text
        if quantity > 0:
            self.data['items'][key] = min(quantity, MAX_QUANTITY)
        else:
            self.data['items'].pop(key, None)
        self.save()

    @property
    def branch(self):
        return Branch.objects.select_related('restaurant').filter(pk=self.data['branch_id']).first()

    @property
    def line_items(self):
        """The items in the cart. Any that are no longer sold are left out."""
        items = MenuItem.objects.filter(
            pk__in=self.data['items'], branch_id=self.data['branch_id'],
            is_available=True, deleted_at__isnull=True,
            branch__restaurant__status=Restaurant.Status.ACTIVE,
        ).order_by('name')
        line_items = []
        for item in items:
            quantity = self.data['items'][str(item.pk)]
            line_items.append({'item': item, 'quantity': quantity, 'total': item.price * quantity})
        return line_items