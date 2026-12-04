from django.urls import path

from . import views

app_name = "book"

urlpatterns = [
    path("book/", views.business_book, name="business_book"),
    path("book/export/", views.export_business_book, name="export_business_book"),
    path("book/grid/", views.edit_as_grid, name="grid"),
    path("book/grid/save/", views.grid_save_row, name="grid_save_row"),
    path("book/new/", views.new_operation, name="new_operation"),
    path("book/<int:pk>/", views.operation_page, name="operation"),
    path("book/<int:pk>/edit/", views.edit_operation, name="edit_operation"),
    path("book/charges/<int:pk>/delete/", views.delete_operation_charge, name="delete_operation_charge"),
    path("book/payments/<int:pk>/delete/", views.delete_operation_payment, name="delete_operation_payment"),

    path("bonds/", views.bonds, name="bonds"),
    path("bonds/export/", views.export_bonds, name="export_bonds"),
    path("bonds/new/", views.bond_form, name="new_bond"),
    path("bonds/<int:pk>/", views.bond_form, name="edit_bond"),
    path("bonds/<int:pk>/delete/", views.delete_bond, name="delete_bond"),

    path("customers/", views.customers, name="customers"),
    path("customers/<int:pk>/", views.edit_customer, name="edit_customer"),
    path("customers/<int:pk>/switch/", views.switch_customer, name="switch_customer"),
    path("customers/<int:pk>/statement/", views.customer_statement, name="customer_statement"),

    path("charges/", views.charges, name="charges"),
    path("charges/<int:pk>/", views.edit_charge, name="edit_charge"),
    path("charges/standard/", views.load_standard_charges, name="load_standard_charges"),
]
