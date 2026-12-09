from django.urls import path

from . import sms_views

app_name = "sms"
urlpatterns = [
    path("incoming/", sms_views.incoming, name="incoming"),
    path("delivery/", sms_views.delivery_report, name="delivery"),
]
