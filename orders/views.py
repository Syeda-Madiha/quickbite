from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, PermissionRequiredMixin
from django.shortcuts import get_object_or_404, redirect
from django.views import View
from django.views.generic.base import TemplateView

from restaurants.models import MenuItem

from .cart import MAX_QUANTITY, Cart, CartError

from core.ownership import only_allowed

from .models import Order
from .workflow import BUTTON_LABELS, StatusChangeError, change_status, next_statuses
from uuid import uuid4

from django.views.generic import DetailView, FormView, ListView

from accounts.mixins import CustomerRequiredMixin, RiderRequiredMixin
from .forms import CheckoutForm, QuantityForm
from .services import OrderError, calculate_totals, place_order
from .workflow import BUTTON_LABELS, StatusChangeError, change_status, next_statuses, take_order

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
        line_items = cart.line_items
        return super().get_context_data(
            branch=cart.branch, line_items=line_items, subtotal=sum(line['total'] for line in line_items),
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

class CheckoutView(CustomerRequiredMixin, FormView):
    form_class = CheckoutForm
    template_name = 'orders/checkout.html'

    def get(self, request, *args, **kwargs):
        if not Cart(request).line_items:
            return redirect('cart:detail')
        if not request.user.addresses.exists():
            messages.info(request, 'Add a delivery address first.')
            return redirect('accounts:address_add')
        return super().get(request, *args, **kwargs)

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), 'customer': self.request.user}

    def get_initial(self):
        return {
            'address': self.request.user.addresses.filter(is_default=True).first(),
            'payment_method': 'cash',
            'idempotency_key': uuid4(),
        }

    def get_context_data(self, **kwargs):
        cart = Cart(self.request)
        line_items = cart.line_items
        return super().get_context_data(branch=cart.branch, line_items=line_items, totals=calculate_totals(line_items), **kwargs)

    def form_valid(self, form):
        cart = Cart(self.request)
        data = {**form.cleaned_data, 'idempotency_key': str(form.cleaned_data['idempotency_key'])}
        try:
            order = place_order(customer=self.request.user, branch=cart.branch, line_items=cart.line_items, **data)
        except OrderError as error:
            form.add_error(None, str(error))
            return self.form_invalid(form)
        cart.clear()
        messages.success(self.request, f'Order #{order.pk} is placed.')
        return redirect('orders:detail', pk=order.pk)

class TakeOrderView(RiderRequiredMixin, View):
    http_method_names = ['post']
    def post(self, request, pk):
        try:
            order = take_order(pk, request.user)
        except StatusChangeError as error:
            messages.error(request, str(error))
            return redirect('home')
        messages.success(request, f'Order #{order.pk} is yours. Pick it up from {order.branch}.')
        return redirect('orders:detail', pk=order.pk)