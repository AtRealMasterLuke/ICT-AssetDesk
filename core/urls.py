from django.urls import path

from core import views

urlpatterns = [
    path("", views.settings_home, name="settings"),
    path("retention/", views.retention, name="retention"),
    path("retention/clear/", views.clear_reporters, name="clear_reporters"),
    path("<slug:kind>/", views.reference_list, name="reference_list"),
    path("<slug:kind>/new/", views.reference_edit, name="reference_create"),
    path("<slug:kind>/<int:pk>/", views.reference_edit, name="reference_edit"),
]
