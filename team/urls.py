from django.urls import path

from . import views

app_name = "team"

urlpatterns = [
    path("announcements/", views.announcements, name="announcements"),
    path("announcements/<int:pk>/delete/", views.delete_announcement, name="delete_announcement"),

    path("leave/", views.leave, name="leave"),
    path("leave/<int:pk>/decide/", views.decide_leave, name="decide_leave"),
    path("leave/<int:pk>/withdraw/", views.withdraw_leave, name="withdraw_leave"),

    path("debts/", views.debts, name="debts"),
    path("debts/<int:pk>/decide/", views.decide_debt, name="decide_debt"),
    path("debts/<int:pk>/withdraw/", views.withdraw_debt, name="withdraw_debt"),
    path("debts/<int:pk>/repaid/", views.debt_repaid, name="debt_repaid"),
]
