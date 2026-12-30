from django.urls import path

from . import views

app_name = 'orders'

urlpatterns = [
    path('', views.OrderListView.as_view(), name='list'),
    path('<int:pk>/', views.OrderDetailView.as_view(), name='detail'),
    path('<int:pk>/status/', views.OrderStatusView.as_view(), name='change_status'),
    path('<int:pk>/take/', views.TakeOrderView.as_view(), name='take'),
]
