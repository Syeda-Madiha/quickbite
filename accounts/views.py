from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.shortcuts import get_object_or_404, redirect
from django.views import View
from django.views.generic import FormView, ListView, TemplateView

from .forms import AddressForm, CustomerSignupForm, RiderSignupForm
from .mixins import CustomerRequiredMixin
from .models import User
from .services import add_address, delete_address, set_default_address


class HomeView(TemplateView):
    templates = {
        User.UserType.CUSTOMER: 'customer/home.html',
        User.UserType.RIDER: 'rider/home.html',
        User.UserType.STAFF: 'staff/home.html',
    }

    def get_template_names(self):
        user = self.request.user
        if not user.is_authenticated:
            return ['home.html']
        return [self.templates.get(user.user_type, 'home.html')]


class SignupView(FormView):
    template_name = 'accounts/signup.html'

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect(settings.LOGIN_REDIRECT_URL)
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        user = form.save()
        login(self.request, user, backend='django.contrib.auth.backends.ModelBackend')
        messages.success(self.request, f'Welcome to QuickBite, {user.name}!')
        return redirect(settings.LOGIN_REDIRECT_URL)


class CustomerSignupView(SignupView):
    form_class = CustomerSignupForm


class RiderSignupView(SignupView):
    form_class = RiderSignupForm


class AddressListView(CustomerRequiredMixin, ListView):
    template_name = 'customer/address_list.html'
    context_object_name = 'addresses'

    def get_queryset(self):
        return self.request.user.addresses.order_by('-is_default', 'id')


class AddressCreateView(CustomerRequiredMixin, FormView):
    form_class = AddressForm
    template_name = 'customer/address_form.html'

    def form_valid(self, form):
        add_address(user=self.request.user, **form.cleaned_data)
        return redirect('accounts:addresses')


class AddressSetDefaultView(CustomerRequiredMixin, View):
    def post(self, request, pk):
        set_default_address(get_object_or_404(request.user.addresses, pk=pk))
        return redirect('accounts:addresses')


class AddressDeleteView(CustomerRequiredMixin, View):
    def post(self, request, pk):
        delete_address(get_object_or_404(request.user.addresses, pk=pk))
        return redirect('accounts:addresses')