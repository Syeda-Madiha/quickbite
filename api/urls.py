"""API URLs. The router makes the list and detail URLs for each viewset:

/api/                      the API's front page (in the browser: links to everything)
/api/restaurants/          /api/restaurants/<id>/
/api/menu-items/           /api/menu-items/<id>/
/api/orders/               /api/orders/<id>/          /api/orders/<id>/status/
/api/me/
"""

from django.urls import path
from rest_framework.permissions import AllowAny
from rest_framework.routers import APIRootView, DefaultRouter

from . import views

app_name = 'api'



class PublicAPIRootView(APIRootView):
    """The /api/ front page only lists links, so visitors may open it too."""

    permission_classes = [AllowAny]


router = DefaultRouter()
router.APIRootView = PublicAPIRootView
router.register('restaurants', views.RestaurantViewSet, basename='restaurant')
router.register('menu-items', views.MenuItemViewSet, basename='menuitem')
router.register('orders', views.OrderViewSet, basename='order')

urlpatterns = [
    path('me/', views.MeView.as_view(), name='me'),
    *router.urls,
]
