from django.contrib.auth.mixins import LoginRequiredMixin, PermissionRequiredMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.db.models import Prefetch
from django.shortcuts import get_object_or_404
from django.urls import reverse_lazy
from django.utils.functional import cached_property
from django.views.generic import CreateView, ListView, UpdateView

from core.ownership import only_allowed

from .forms import MenuItemForm
from .models import Branch, MenuItem, Restaurant

# Same three layers of protection as the orders pages:
#   not logged in -> login page; role not allowed -> 403; not YOUR row -> 404.


class MyRestaurantsView(LoginRequiredMixin, PermissionRequiredMixin, ListView):
    """The restaurants the logged-in user owns, with their branches and menus."""

    permission_required = 'restaurants.change_restaurant'  # only owners (and admins) have this
    template_name = 'restaurants/my_restaurants.html'
    context_object_name = 'restaurants'

    def get_queryset(self):
        live_items = MenuItem.objects.filter(deleted_at__isnull=True).order_by('name')
        # "My" restaurants means the ones you own, even for an admin (who can see
        # every restaurant in the Django admin instead).
        return (
            Restaurant.objects.filter(owner=self.request.user)
            .order_by('name')
            # Load all branches and menu items in 2 extra queries, not one per branch.
            .prefetch_related(
                Prefetch('branches', queryset=Branch.objects.order_by('id')
                         .prefetch_related(Prefetch('menu_items', queryset=live_items))),
            )
        )


class MenuItemCreateView(LoginRequiredMixin, PermissionRequiredMixin, SuccessMessageMixin, CreateView):
    """Add a dish to one of the owner's branches: /restaurants/branches/<branch id>/menu-items/add/"""

    permission_required = 'restaurants.add_menuitem'
    form_class = MenuItemForm
    template_name = 'restaurants/menu_item_form.html'
    success_url = reverse_lazy('restaurants:mine')
    success_message = 'Added %(name)s to the menu.'

    @cached_property
    def branch(self):
        # Only branches this user may change (their own). Anyone else's -> 404.
        branches = only_allowed(Branch.objects.select_related('restaurant'), self.request.user, 'change')
        return get_object_or_404(branches, pk=self.kwargs['branch_id'])

    def get_context_data(self, **kwargs):
        return super().get_context_data(branch=self.branch, **kwargs)

    def form_valid(self, form):
        form.instance.branch = self.branch
        return super().form_valid(form)


class MenuItemUpdateView(LoginRequiredMixin, PermissionRequiredMixin, SuccessMessageMixin, UpdateView):
    """Edit a dish: /restaurants/menu-items/<id>/edit/"""

    permission_required = 'restaurants.change_menuitem'
    form_class = MenuItemForm
    template_name = 'restaurants/menu_item_form.html'
    success_url = reverse_lazy('restaurants:mine')
    success_message = 'Saved %(name)s.'

    def get_queryset(self):
        # UpdateView finds the item by pk inside this queryset, so another
        # restaurant's item -> 404.
        items = MenuItem.objects.filter(deleted_at__isnull=True).select_related('branch__restaurant')
        return only_allowed(items, self.request.user, 'change')

    def get_context_data(self, **kwargs):
        return super().get_context_data(branch=self.object.branch, **kwargs)
