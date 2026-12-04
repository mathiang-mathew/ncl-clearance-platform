from django.urls import path

from . import views

app_name = "documents"

urlpatterns = [
    path("documents/", views.documents, name="documents"),
    path("documents/new/", views.new_document, name="new_document"),
    path("documents/<int:pk>/", views.document_page, name="document"),
    path("documents/<int:pk>/delete/", views.delete_document, name="delete_document"),
    path("documents/files/<int:pk>/", views.open_file, name="open_file"),
    path("documents/files/<int:pk>/delete/", views.delete_file, name="delete_file"),
]
