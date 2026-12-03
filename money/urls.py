from django.urls import path

from . import views

app_name = "money"

urlpatterns = [
    path("cash/", views.cash_book, name="cash_book"),
    path("cash/entries/<int:pk>/delete/", views.delete_cash_entry, name="delete_cash_entry"),
    path("cash/<str:day>/reopen/", views.reopen_day, name="reopen_day"),

    path("bank/", views.bank_accounts, name="bank_accounts"),
    path("bank/<int:pk>/", views.bank_account, name="bank_account"),
    path("bank/entries/<int:pk>/delete/", views.delete_bank_entry, name="delete_bank_entry"),

    path("field/", views.field_ledger, name="field_ledger"),
    path("field/entries/<int:pk>/delete/", views.delete_field_entry, name="delete_field_entry"),
]
