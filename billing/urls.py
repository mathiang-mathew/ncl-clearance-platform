from django.urls import path

from . import views

app_name = "billing"

urlpatterns = [
    path("monthly-fee/", views.monthly_fee, name="monthly_fee"),
]
