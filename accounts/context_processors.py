from django.conf import settings


def platform(request):
    """Makes the platform name available in every template as {{ platform_name }}."""
    return {"platform_name": settings.PLATFORM_NAME}
