from django.urls import path

from tickets import views

urlpatterns = [
    path("", views.ticket_list, name="ticket_list"),
    path("new/", views.ticket_create, name="ticket_create"),
    path("reset/", views.reset_create, name="reset_create"),
    path("similar/", views.similar, name="ticket_similar"),
    path("export.csv", views.ticket_export, name="ticket_export"),
    path("<int:pk>/", views.ticket_detail, name="ticket_detail"),
    path("<int:pk>/edit/", views.ticket_edit, name="ticket_edit"),
    path("<int:pk>/resolve/", views.ticket_resolve, name="ticket_resolve"),
    path("<int:pk>/reopen/", views.ticket_reopen, name="ticket_reopen"),
    path("<int:pk>/escalate/", views.ticket_escalate, name="ticket_escalate"),
    path("<int:pk>/return/", views.ticket_return, name="ticket_return"),
]
