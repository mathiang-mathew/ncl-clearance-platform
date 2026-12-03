from django.urls import path

from . import views

app_name = "money"

urlpatterns = [
    path("cash/", views.cash_book, name="cash_book"),
    path("cash/entries/<int:pk>/delete/", views.delete_cash_entry, name="delete_cash_entry"),
    path("cash/<str:day>/reopen/", views.reopen_day, name="reopen_day"),
]
