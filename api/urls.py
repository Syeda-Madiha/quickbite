"""API URLs. The router makes the list and detail URLs for each viewset:

/api/                      the API's front page (in the browser: links to everything)
/api/restaurants/          /api/restaurants/<id>/
/api/menu-items/           /api/menu-items/<id>/
/api/orders/               /api/orders/<id>/          /api/orders/<id>/status/
/api/me/
/api/token/                POST phone + password -> access and refresh tokens (JWT login)
/api/token/refresh/        POST a refresh token -> a new access token
/api/docs/                 the docs page (Swagger), made from /api/schema/
"""

from django.urls import path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework.permissions import AllowAny
from rest_framework.routers import APIRootView, DefaultRouter
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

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
    # JWT login. These two views need no login themselves (that's how you get one).
    path('token/', TokenObtainPairView.as_view(), name='token'),
    path('token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
    # API docs: /api/schema/ is the OpenAPI description (YAML); /api/docs/ shows it as a page.
    path('schema/', SpectacularAPIView.as_view(), name='schema'),
    path('docs/', SpectacularSwaggerView.as_view(url_name='api:schema'), name='docs'),
    *router.urls,
]
