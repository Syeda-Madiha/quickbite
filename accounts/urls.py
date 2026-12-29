from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

# The namespace for this app's URLs. In code and templates you refer to them
# as 'accounts:<name>', e.g. 'accounts:login', so they can't clash with a
# URL of the same name in another app.
app_name = 'accounts'

urlpatterns = [
    # Django's built-in views do the hard parts: checking the password,
    # starting the session and protecting the form with a CSRF token.
    # Because User.USERNAME_FIELD = 'phone', the form asks for a phone number.
    path(
        'login/',
        auth_views.LoginView.as_view(
            template_name='accounts/login.html',
            # Someone already logged in who opens /accounts/login/ is sent on
            # to LOGIN_REDIRECT_URL instead of seeing the form again.
            redirect_authenticated_user=True,
        ),
        name='login',
    ),
    # Logout only accepts POST (a form with a button), not a plain link.
    # Otherwise any page could log you out with a hidden <img src=".../logout/">.
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('signup/', views.CustomerSignupView.as_view(), name='signup'),
    path('signup/rider/', views.RiderSignupView.as_view(), name='rider_signup'),
    path('addresses/', views.AddressListView.as_view(), name='addresses'),
    path('addresses/add/', views.AddressCreateView.as_view(), name='address_add'),
    path('addresses/<int:pk>/edit/', views.AddressUpdateView.as_view(), name='address_edit'),
    path('addresses/<int:pk>/default/', views.AddressSetDefaultView.as_view(), name='address_default'),
    path('addresses/<int:pk>/delete/', views.AddressDeleteView.as_view(), name='address_delete'),
    path('rider/online/', views.RiderOnlineView.as_view(), name='rider_online'),
]
