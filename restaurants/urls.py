from django.urls import path

from . import views

app_name = 'restaurants'

urlpatterns = [
    # Browsing (everyone)
    path('', views.BranchListView.as_view(), name='list'),
    path('branches/<int:pk>/', views.BranchMenuView.as_view(), name='menu'),
    # Owners: menus and staff
    path('mine/', views.MyRestaurantsView.as_view(), name='mine'),
    path('branches/<int:branch_id>/menu-items/add/', views.MenuItemCreateView.as_view(), name='add_menu_item'),
    path('menu-items/<int:pk>/edit/', views.MenuItemUpdateView.as_view(), name='edit_menu_item'),
    path('branches/<int:branch_id>/staff/add/', views.StaffCreateView.as_view(), name='add_staff'),
    path('staff/<int:pk>/remove/', views.StaffRemoveView.as_view(), name='remove_staff'),
]
