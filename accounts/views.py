from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.shortcuts import get_object_or_404, redirect
from django.views import View
from django.views.generic import FormView, ListView, TemplateView, UpdateView

from .forms import AddressForm, CustomerSignupForm, RiderSignupForm
from .home import DASHBOARDS, main_role
from .mixins import CustomerRequiredMixin, RiderRequiredMixin
from .models import Rider
from .services import RiderNotVerified, add_address, delete_address, set_default_address, set_rider_online


class HomeView(TemplateView):
    """The home page. Visitors see the welcome page; everyone else sees the
    dashboard of their main role (see accounts/home.py)."""

    def get_template_names(self):
        role = main_role(self.request.user)
        if role in DASHBOARDS:
            return [DASHBOARDS[role][0]]
        return ['home.html']

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        role = main_role(self.request.user)
        if role in DASHBOARDS:
            context.update(DASHBOARDS[role][1](self.request.user))
        return context


# ---------- signup ----------

class SignupView(FormView):
    """Shows a signup form (GET) and creates the account (POST).

    The form's save() decides what kind of account it is (see accounts/forms.py),
    so the customer and rider pages only differ in their form and wording.
    """

    template_name = 'accounts/signup.html'
    kind = None  # 'customer' or 'rider', used by the template for the tabs and wording

    def dispatch(self, request, *args, **kwargs):
        # Someone already logged in doesn't need to sign up again.
        if request.user.is_authenticated:
            return redirect(settings.LOGIN_REDIRECT_URL)
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        return super().get_context_data(kind=self.kind, **kwargs)

    def form_valid(self, form):
        user = form.save()
        # Log them in straight away. With more than one entry in
        # AUTHENTICATION_BACKENDS, Django needs to be told which one to use.
        login(self.request, user, backend='django.contrib.auth.backends.ModelBackend')
        messages.success(self.request, self.welcome_message(user))
        return redirect(settings.LOGIN_REDIRECT_URL)

    def welcome_message(self, user):
        return f'Welcome to QuickBite, {user.name}!'


class CustomerSignupView(SignupView):
    form_class = CustomerSignupForm
    kind = 'customer'


class RiderSignupView(SignupView):
    form_class = RiderSignupForm
    kind = 'rider'

    def welcome_message(self, user):
        return f'Welcome aboard, {user.name}! We will check your licence, then you can start delivering.'


# ---------- addresses (customers only) ----------

class AddressListView(CustomerRequiredMixin, ListView):
    template_name = 'customer/address_list.html'
    context_object_name = 'addresses'

    def get_queryset(self):
        # Only this customer's own addresses: nobody can reach someone else's.
        return self.request.user.addresses.order_by('-is_default', 'id')


class AddressCreateView(CustomerRequiredMixin, FormView):
    form_class = AddressForm
    template_name = 'customer/address_form.html'

    def form_valid(self, form):
        address = add_address(user=self.request.user, **form.cleaned_data)
        messages.success(self.request, f'Saved {address.label or "your address"}.')
        return redirect('accounts:addresses')


class AddressUpdateView(CustomerRequiredMixin, UpdateView):
    form_class = AddressForm
    template_name = 'customer/address_form.html'
    context_object_name = 'address'

    def get_queryset(self):
        # Someone else's address id gives 404, the same as one that doesn't exist.
        return self.request.user.addresses.all()

    def form_valid(self, form):
        form.save()
        messages.success(self.request, 'Address updated.')
        return redirect('accounts:addresses')


class AddressSetDefaultView(CustomerRequiredMixin, View):
    http_method_names = ['post']

    def post(self, request, pk):
        address = get_object_or_404(request.user.addresses, pk=pk)
        set_default_address(address)
        messages.success(request, f'{address.label or address.line1} is now your default address.')
        return redirect('accounts:addresses')


class AddressDeleteView(CustomerRequiredMixin, View):
    http_method_names = ['post']

    def post(self, request, pk):
        delete_address(get_object_or_404(request.user.addresses, pk=pk))
        messages.success(request, 'Address deleted.')
        return redirect('accounts:addresses')


# ---------- riders ----------

class RiderOnlineView(RiderRequiredMixin, View):
    """POST online=1 to go online, online=0 to go offline."""

    http_method_names = ['post']

    def post(self, request):
        rider = get_object_or_404(Rider, user=request.user)
        online = request.POST.get('online') == '1'
        try:
            set_rider_online(rider, online)
        except RiderNotVerified as error:
            messages.error(request, str(error))
        else:
            messages.success(request, 'You are online. New deliveries can come to you.' if online
                             else 'You are offline. Take a break!')
        return redirect('home')
