from django.urls import path

from . import views

app_name = "book"

urlpatterns = [
    path("customers/", views.customers, name="customers"),
    path("customers/<int:pk>/", views.edit_customer, name="edit_customer"),
    path("customers/<int:pk>/switch/", views.switch_customer, name="switch_customer"),

    path("charges/", views.charges, name="charges"),
    path("charges/<int:pk>/", views.edit_charge, name="edit_charge"),
]
