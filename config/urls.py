from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

admin.site.site_header = f"{settings.PLATFORM_NAME} admin"
admin.site.site_title = settings.PLATFORM_NAME
admin.site.index_title = "Companies, people, invitations and fees"

urlpatterns = [
    path(settings.ADMIN_PATH, admin.site.urls),
    path("", include("accounts.urls")),
    path("", include("workspace.urls")),
    path("", include("billing.urls")),
    path("", include("team.urls")),
    path("", include("book.urls")),
    path("", include("money.urls")),
    path("", include("documents.urls")),
]

# On my laptop, Django also serves uploaded logos. On the server, Nginx does it.
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
