from django.urls import path

from .views import BranchListView, MyRestaurantsView, BranchMenuView, MenuItemCreateView, MenuItemUpdateView

app_name = 'restaurants'

urlpatterns = [
    path('', BranchListView.as_view(), name='list'),
    path('branches/<int:pk>/', BranchMenuView.as_view(), name='menu'),
    path('mine/', MyRestaurantsView.as_view(), name='mine'),
    path('branches/<int:branch_id>/menu-items/add/', MenuItemCreateView.as_view(), name='add_menu_item'),
    path('menu-items/<int:pk>/edit/', MenuItemUpdateView.as_view(), name='edit_menu_item'),
]
