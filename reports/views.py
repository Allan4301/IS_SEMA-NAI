"""Public pages: home, report form, tracking and the ward-level view."""

from django.contrib import messages
from django.db.models import Count, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import get_language
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET

from .forms import ReportForm, TrackForm
from .models import Report, Ward
from .services import intake


def _lang():
    return (get_language() or "en")[:2]


def _counts(qs):
    return qs.aggregate(
        open=Count("pk", filter=Q(status__in=Report.OPEN_STATUSES)),
        resolved=Count("pk", filter=Q(status=Report.Status.RESOLVED)),
        total=Count("pk"),
    )


def home(request):
    reports = Report.objects.filter(duplicate_of__isnull=True)
    recent = reports.select_related("category", "ward")[:6]
    return render(
        request,
        "reports/home.html",
        {"counts": _counts(reports), "recent": recent, "track_form": TrackForm(), "lang": _lang()},
    )


def report_new(request):
    language = _lang()
    if request.method == "POST":
        form = ReportForm(request.POST, request.FILES, language=language)
        if form.is_valid():
            data = form.cleaned_data
            report = intake.create_report(
                description=data["description"],
                channel=Report.Channel.WEB,
                ward=data["ward"],
                location_text=data["location_text"],
                latitude=data["latitude"],
                longitude=data["longitude"],
                category=data["category"],
                phone=data["phone"] or None,
                name=data["name"],
                language=language,
                photo=data["photo"],
            )
            request.session.setdefault("my_reports", [])
            request.session["my_reports"] = [report.reference, *request.session["my_reports"]][:20]
            return redirect("report_created", reference=report.reference)
    else:
        initial = {}
        if request.GET.get("ward"):
            initial["ward"] = Ward.objects.filter(slug=request.GET["ward"]).first()
        form = ReportForm(initial=initial, language=language)
    return render(request, "reports/report_form.html", {"form": form})


def report_created(request, reference):
    report = get_object_or_404(Report.objects.select_related("category", "ward", "duplicate_of"), reference=reference)
    # Only the browser that submitted the report sees the confirmation page.
    if reference not in request.session.get("my_reports", []):
        return redirect("track_report", reference=reference)
    return render(request, "reports/report_created.html", {"report": report, "lang": _lang()})


def track(request):
    form = TrackForm(request.GET or None)
    if form.is_valid():
        return redirect("track_report", reference=form.cleaned_data["reference"])
    return render(request, "reports/track.html", {"form": form})


def track_report(request, reference):
    report = Report.objects.select_related("category", "ward", "department", "duplicate_of").filter(
        reference=reference.upper()
    ).first()
    if report is None:
        messages.error(request, _("We could not find a report with reference %(ref)s.") % {"ref": reference.upper()})
        return redirect("track")
    updates = report.updates.filter(is_public=True)
    root = report.root
    return render(
        request,
        "reports/track_report.html",
        {
            "report": report,
            "updates": updates,
            "root": root,
            "linked_count": root.duplicates.count() + 1,
            "photos": report.attachments.all(),
            "lang": _lang(),
            "steps": _progress_steps(report),
        },
    )


def _progress_steps(report):
    order = [Report.Status.RECEIVED, Report.Status.ASSIGNED, Report.Status.IN_PROGRESS, Report.Status.RESOLVED]
    if report.status == Report.Status.CLOSED:
        order = [Report.Status.RECEIVED, Report.Status.CLOSED]
    current = order.index(report.status) if report.status in order else 0
    return [
        {"label": Report.Status(s).label, "state": "done" if i < current else "current" if i == current else "todo"}
        for i, s in enumerate(order)
    ]


def wards(request):
    sub_counties = {}
    qs = Ward.objects.annotate(
        open_count=Count(
            "reports", filter=Q(reports__status__in=Report.OPEN_STATUSES, reports__duplicate_of__isnull=True)
        ),
        resolved_count=Count(
            "reports", filter=Q(reports__status=Report.Status.RESOLVED, reports__duplicate_of__isnull=True)
        ),
    ).order_by("sub_county", "name")
    for ward in qs:
        sub_counties.setdefault(ward.sub_county, []).append(ward)
    max_open = max((w.open_count for w in qs), default=0) or 1
    return render(request, "reports/wards.html", {"sub_counties": sub_counties, "max_open": max_open})


def ward_detail(request, slug):
    ward = get_object_or_404(Ward, slug=slug)
    reports = ward.reports.filter(duplicate_of__isnull=True).select_related("category")
    state = request.GET.get("show", "open")
    if state == "resolved":
        listed = reports.filter(status=Report.Status.RESOLVED)
    elif state == "all":
        listed = reports
    else:
        state = "open"
        listed = reports.filter(status__in=Report.OPEN_STATUSES)
    by_category = (
        reports.values("category__name", "category__name_sw")
        .annotate(
            open=Count("pk", filter=Q(status__in=Report.OPEN_STATUSES)),
            resolved=Count("pk", filter=Q(status=Report.Status.RESOLVED)),
        )
        .order_by("-open")
    )
    return render(
        request,
        "reports/ward_detail.html",
        {
            "ward": ward,
            "counts": _counts(reports),
            "listed": listed[:100],
            "show": state,
            "by_category": by_category,
            "lang": _lang(),
        },
    )


@require_GET
def reports_geojson(request):
    """Public map data. Includes no personal details."""
    qs = Report.objects.filter(duplicate_of__isnull=True, latitude__isnull=False).select_related("category", "ward")
    if request.GET.get("ward"):
        qs = qs.filter(ward__slug=request.GET["ward"])
    show = request.GET.get("show", "open")
    if show == "open":
        qs = qs.filter(status__in=Report.OPEN_STATUSES)
    elif show == "resolved":
        qs = qs.filter(status=Report.Status.RESOLVED)
    language = _lang()
    features = [
        {
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [r.longitude, r.latitude]},
            "properties": {
                "reference": r.reference,
                "category": r.category.localised_name(language) if r.category else _("Being reviewed"),
                "status": r.status,
                "status_label": r.get_status_display(),
                "ward": r.ward.name if r.ward else "",
                "url": r.get_absolute_url(),
                "created": r.created_at.date().isoformat(),
            },
        }
        for r in qs[:1000]
    ]
    return JsonResponse({"type": "FeatureCollection", "features": features})

