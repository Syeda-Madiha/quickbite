from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, PermissionRequiredMixin
from django.shortcuts import get_object_or_404, redirect
from django.views import View
from django.views.generic import DetailView, ListView
from django.views.generic.base import TemplateView

from restaurants.models import MenuItem

from .cart import MAX_QUANTITY, Cart, CartError
from .forms import QuantityForm

from core.ownership import only_allowed

from .models import Order
from .workflow import BUTTON_LABELS, StatusChangeError, change_status, next_statuses

# How these pages are protected, in order:
#   1. LoginRequiredMixin:       not logged in            -> sent to the login page
#   2. PermissionRequiredMixin:  role can't view orders   -> 403 Forbidden
#   3. get_queryset + only_allowed: not YOUR order        -> 404 Not Found
#
# Why 404 and not 403 for someone else's order: a 403 would confirm that order
# 12345 exists. A 404 tells a curious user nothing, as if the order wasn't there.


class OrderListView(LoginRequiredMixin, PermissionRequiredMixin, ListView):
    """One "Orders" page for every role. Each person sees the orders they're connected to:
    customers their own, owners and staff their branches', riders their deliveries."""

    permission_required = 'orders.view_order'
    template_name = 'orders/order_list.html'
    context_object_name = 'orders'
    paginate_by = 20  # an admin can see 225,000 orders, so show 20 per page

    def get_queryset(self):
        return (
            only_allowed(Order.objects.all(), self.request.user)
            # select_related: fetch the customer and restaurant in the same query,
            # instead of one extra query per row in the table.
            .select_related('customer', 'branch__restaurant')
            .order_by('-placed_at')
        )


class OrderDetailView(LoginRequiredMixin, PermissionRequiredMixin, DetailView):
    permission_required = 'orders.view_order'
    template_name = 'orders/order_detail.html'
    context_object_name = 'order'

    def get_queryset(self):
        # DetailView looks up the order by pk INSIDE this queryset. An order that
        # isn't the user's isn't in it, so Django answers 404 by itself.
        return (
            only_allowed(Order.objects.all(), self.request.user)
            .select_related('customer', 'branch__restaurant', 'rider__user')
            .prefetch_related('items', 'status_history__changed_by')
        )

    def get_context_data(self, **kwargs):
        # The status buttons this user may press now, as (status, label) pairs.
        buttons = [(status, BUTTON_LABELS[status]) for status in next_statuses(self.request.user, self.object)]
        return super().get_context_data(status_buttons=buttons, **kwargs)


class OrderStatusView(LoginRequiredMixin, View):
    """Changes an order's status: POST /orders/<pk>/status/ with status=<new status>.

    Only POST (View sends 405 for anything else), because it changes data.
    """

    http_method_names = ['post']

    def post(self, request, pk):
        # Someone else's order -> 404, the same as on the detail page.
        order = get_object_or_404(only_allowed(Order.objects.all(), request.user), pk=pk)
        new_status = request.POST.get('status', '')
        try:
            order = change_status(order, new_status, request.user)
        except StatusChangeError as error:
            messages.error(request, str(error))
        else:
            messages.success(request, f'Order #{order.pk} is now {order.get_status_display().lower()}.')
        return redirect('orders:detail', pk=order.pk)

class CartView(TemplateView):
    template_name = 'orders/cart.html'

    def get_context_data(self, **kwargs):
        cart = Cart(self.request)
        lines = cart.lines
        return super().get_context_data(
            branch=cart.branch, lines=lines, subtotal=sum(line['total'] for line in lines),
            max_quantity=MAX_QUANTITY, **kwargs
        )


class CartAddView(View):
    def post(self, request, item_id):
        items = MenuItem.objects.filter(is_available=True, deleted_at__isnull=True, branch__restaurant__status='active')
        item = get_object_or_404(items.select_related('branch'), pk=item_id)
        try:
            Cart(request).add(item)
        except CartError as error:
            messages.error(request, str(error))
        else:
            messages.success(request, f'Added {item.name} to your cart.')
        return redirect('restaurants:menu', pk=item.branch_id)


class CartUpdateView(View):
    def post(self, request, item_id):
        form = QuantityForm(request.POST)
        if form.is_valid():
            Cart(request).set_quantity(item_id, form.cleaned_data['quantity'])
        else:
            messages.error(request, f'Choose a quantity from 0 to {MAX_QUANTITY}.')
        return redirect('cart:detail')


class CartClearView(View):
    def post(self, request):
        Cart(request).clear()
        return redirect('cart:detail')