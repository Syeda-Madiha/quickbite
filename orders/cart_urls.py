from django.urls import path

from . import views

app_name = 'cart'

urlpatterns = [
    path('', views.CartView.as_view(), name='detail'),
    path('add/<int:item_id>/', views.CartAddView.as_view(), name='add'),
    path('update/<int:item_id>/', views.CartUpdateView.as_view(), name='update'),
    path('clear/', views.CartClearView.as_view(), name='clear'),
    path('checkout/', views.CheckoutView.as_view(), name='checkout'),
]