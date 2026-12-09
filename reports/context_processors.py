from django.conf import settings


def site(request):
    return {"SMS_SHORTCODE": settings.SMS_SHORTCODE}
