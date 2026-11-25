from django.urls import include, path

from core.views import home

urlpatterns = [
    path("", home, name="home"),
    path("account/", include("accounts.urls")),
    path("assets/", include("assets.urls")),
    path("tickets/", include("tickets.urls")),
    path("audit/", include("audit.urls")),
    path("settings/", include("core.urls")),
]
