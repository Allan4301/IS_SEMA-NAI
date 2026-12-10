from django.urls import path

from . import staff_views

app_name = "staff"
urlpatterns = [
    path("", staff_views.dashboard, name="dashboard"),
    path("reports/<str:reference>/", staff_views.report_detail, name="report_detail"),
    path("reports/<str:reference>/status/", staff_views.change_status, name="change_status"),
    path("reports/<str:reference>/category/", staff_views.change_category, name="change_category"),
    path("reports/<str:reference>/assign/", staff_views.assign_report, name="assign"),
    path("reports/<str:reference>/group/", staff_views.group_report, name="group"),
    path("reports/<str:reference>/ungroup/", staff_views.ungroup_report, name="ungroup"),
]
