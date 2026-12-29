"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import include, path

from accounts.views import HomeView

urlpatterns = [
    # The home page: templates/home.html. A TemplateView only renders a template,
    # with no extra data; `user` is still available because every template gets it.
    # LOGIN_REDIRECT_URL and LOGOUT_REDIRECT_URL point here by its name, 'home'.
    path('admin/', admin.site.urls),
    # Every URL in accounts/urls.py starts with /accounts/
    # e.g. 'login/' there becomes /accounts/login/
    path('accounts/', include('accounts.urls')),
    path('orders/', include('orders.urls')),
    path('restaurants/', include('restaurants.urls')),
    # The JSON API (Django REST Framework).
    path('api/', include('api.urls')),
    # Log in / log out links on the browsable API pages.
    path('api-auth/', include('rest_framework.urls')),
    path('', HomeView.as_view(), name='home'),
    path('cart/', include('orders.cart_urls')),
]
