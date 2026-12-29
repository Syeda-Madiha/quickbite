from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.shortcuts import redirect
from django.urls import reverse_lazy
from django.views.generic import CreateView

from .forms import CustomerSignupForm


class CustomerSignupView(CreateView):
    """Shows the signup form (GET) and creates the customer (POST).

    CreateView is one of Django's built-in "generic" views. It already does:
      GET  -> show an empty form
      POST -> check the form; if it has errors, show it again with the errors;
              if it's valid, call form_valid(), which saves it and redirects.
    So we only write the parts that are special to signup.
    """

    form_class = CustomerSignupForm
    template_name = 'accounts/signup.html'
    # reverse_lazy (not reverse) because URLs aren't loaded yet when this class is defined.
    success_url = reverse_lazy(settings.LOGIN_REDIRECT_URL)

    def dispatch(self, request, *args, **kwargs):
        # Someone already logged in doesn't need to sign up again.
        if request.user.is_authenticated:
            return redirect(settings.LOGIN_REDIRECT_URL)
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        # super() calls form.save() (user_type + Customer role happen there)
        # and builds the redirect response.
        response = super().form_valid(form)
        # Log the new customer in straight away, so they don't have to type
        # their phone and password a second time. With more than one entry in
        # AUTHENTICATION_BACKENDS, Django needs to be told which one logged them in.
        login(self.request, self.object, backend='django.contrib.auth.backends.ModelBackend')
        # A one-time message, shown on the next page (see base.html).
        messages.success(self.request, f'Welcome to QuickBite, {self.object.name}!')
        return response
