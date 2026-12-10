from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("report/", views.report_new, name="report_new"),
    path("report/<str:reference>/sent/", views.report_created, name="report_created"),
    path("track/", views.track, name="track"),
    path("track/<str:reference>/", views.track_report, name="track_report"),
    path("wards/", views.wards, name="wards"),
    path("wards/<slug:slug>/", views.ward_detail, name="ward_detail"),
    path("api/reports.geojson", views.reports_geojson, name="reports_geojson"),
]
