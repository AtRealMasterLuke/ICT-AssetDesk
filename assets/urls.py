from django.urls import path

from assets import views

urlpatterns = [
    path("", views.asset_list, name="asset_list"),
    path("new/", views.asset_create, name="asset_create"),
    path("<int:pk>/", views.asset_detail, name="asset_detail"),
    path("<int:pk>/edit/", views.asset_edit, name="asset_edit"),
    path("<int:pk>/move/", views.asset_move, name="asset_move"),
    path("<int:pk>/retire/", views.asset_retire, name="asset_retire"),
    path("<int:pk>/label/", views.asset_label, name="asset_label"),
]
