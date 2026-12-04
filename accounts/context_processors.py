from django.conf import settings


def platform(request):
    """
    Makes the brand values available in every template:
    {{ platform_name }} and {{ platform_owner }}.
    """
    return {
        "platform_name": settings.PLATFORM_NAME,
        "platform_owner": settings.PLATFORM_OWNER,
    }
