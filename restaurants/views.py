import logging

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, PermissionRequiredMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.db.models import Prefetch
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.utils.functional import cached_property
from django.views import View
from django.views.generic import CreateView, DetailView, FormView, ListView, UpdateView

from accounts.forms import StaffForm
from accounts.services import remove_staff
from core.ownership import only_allowed

from . import search
from .browse import default_address, deliverable_branches
from .forms import MenuItemForm
from .models import Branch, MenuItem, Restaurant, RestaurantStaff

logger = logging.getLogger(__name__)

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
                Prefetch('branches', queryset=Branch.objects.order_by('id').prefetch_related(
                    Prefetch('menu_items', queryset=live_items),
                    Prefetch('staff', queryset=RestaurantStaff.objects.select_related('user').order_by('user__name')),
                )),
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


# ---------- staff (restaurant owners) ----------

class StaffCreateView(LoginRequiredMixin, PermissionRequiredMixin, FormView):
    """An owner adds a staff member to one of their branches: /restaurants/branches/<id>/staff/add/"""

    permission_required = 'restaurants.add_restaurantstaff'
    form_class = StaffForm
    template_name = 'restaurants/staff_form.html'

    @cached_property
    def branch(self):
        # Only the owner's own branches; anyone else's branch id gives 404.
        branches = only_allowed(Branch.objects.select_related('restaurant'), self.request.user, 'change')
        return get_object_or_404(branches, pk=self.kwargs['branch_id'])

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), 'branch': self.branch}

    def get_context_data(self, **kwargs):
        return super().get_context_data(branch=self.branch, **kwargs)

    def form_valid(self, form):
        user = form.save()
        messages.success(
            self.request,
            f'Added {user.name}. They can now log in with {user.phone} and the password you chose.',
        )
        return redirect('restaurants:mine')


class StaffRemoveView(LoginRequiredMixin, PermissionRequiredMixin, View):
    """POST /restaurants/staff/<id>/remove/ takes a staff member off a branch."""

    permission_required = 'restaurants.delete_restaurantstaff'
    http_method_names = ['post']

    def post(self, request, pk):
        rows = only_allowed(RestaurantStaff.objects.select_related('user', 'branch__restaurant'), request.user, 'delete')
        row = get_object_or_404(rows, pk=pk)
        if row.user_id == row.branch.restaurant.owner_id:
            messages.error(request, "You can't remove the restaurant's owner.")
        else:
            remove_staff(row)
            messages.success(request, f'{row.user.name} no longer works at {row.branch.address}.')
        return redirect('restaurants:mine')


# ---------- browsing and the menu (everyone, even visitors) ----------

class BranchListView(ListView):
    """Every open branch, one listing each: /restaurants/?q=biryani

    A logged-in customer with a default address only sees branches that
    deliver that far. With a search, Elasticsearch finds and ranks the
    branches (restaurants/search.py); if it's down, the database does a
    simpler search instead, so the page always works.
    """

    template_name = 'restaurants/branch_list.html'
    context_object_name = 'branches'
    paginate_by = 20
    search_backend = None  # 'elasticsearch' or 'database', shown faintly on the page

    @cached_property
    def address(self):
        return default_address(self.request.user)

    @cached_property
    def query(self):
        return self.request.GET.get('q', '').strip()

    def get_queryset(self):
        if self.query and settings.SEARCH_ENABLED:
            results = search.SearchResults(
                self.query, deliverable_branches(None), near=self.address,
            )
            try:
                results.count()  # asks Elasticsearch once, so a failure shows up here
            except search.SearchUnavailable as error:
                logger.warning('Search is unavailable, using the database instead: %s', error)
            else:
                self.search_backend = 'elasticsearch'
                return results
        self.search_backend = 'database' if self.query else None
        return deliverable_branches(self.address, self.query)

    def get_context_data(self, **kwargs):
        return super().get_context_data(
            address=self.address, search=self.query, search_backend=self.search_backend, **kwargs
        )


class BranchMenuView(DetailView):
    """One branch's menu, with "Add to cart" buttons while it's open: /restaurants/branches/<id>/"""

    template_name = 'restaurants/branch_menu.html'
    context_object_name = 'branch'
    queryset = Branch.objects.filter(restaurant__status=Restaurant.Status.ACTIVE).select_related('restaurant')

    def get_context_data(self, **kwargs):
        menu_items = self.object.menu_items.filter(deleted_at__isnull=True, is_available=True).order_by('name')
        return super().get_context_data(menu_items=menu_items, **kwargs)
