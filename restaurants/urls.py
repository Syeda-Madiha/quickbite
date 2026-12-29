from django.urls import path

from . import views

app_name = 'restaurants'

urlpatterns = [
    path('mine/', views.MyRestaurantsView.as_view(), name='mine'),
    path('branches/<int:branch_id>/menu-items/add/', views.MenuItemCreateView.as_view(), name='add_menu_item'),
    path('menu-items/<int:pk>/edit/', views.MenuItemUpdateView.as_view(), name='edit_menu_item'),
]
