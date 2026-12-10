"""Staff dashboard for county officers.

Staff with a department in their StaffProfile see that department's reports.
Staff without one (for example the customer service sub-sector) and
superusers see every report, including the triage queue of reports that
could not be categorised automatically.
"""

from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import user_passes_test
from django.core.paginator import Paginator
from django.db.models import Avg, Count, DurationField, ExpressionWrapper, F, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import AssignForm, CategoryForm, DashboardFilterForm, DuplicateForm, StatusForm
from .models import Report
from .services import intake

staff_required = user_passes_test(lambda u: u.is_active and u.is_staff)


def user_department(user):
    if user.is_superuser:
        return None
    profile = getattr(user, "staff_profile", None)
    return profile.department if profile else None


def visible_reports(user):
    qs = Report.objects.select_related("category", "ward", "department", "assigned_to", "duplicate_of")
    department = user_department(user)
    return qs.filter(department=department) if department else qs


def _get_report(request, reference):
    return get_object_or_404(visible_reports(request.user), reference=reference)


@staff_required
def dashboard(request):
    base = visible_reports(request.user)
    params = request.GET.copy()
    if not params:
        params["grouped"] = "on"
    form = DashboardFilterForm(params)
    qs = base
    if form.is_valid():
        data = form.cleaned_data
        if data["q"]:
            qs = qs.filter(
                Q(reference__icontains=data["q"]) | Q(description__icontains=data["q"]) | Q(location_text__icontains=data["q"])
            )
        if data["status"] == "open":
            qs = qs.filter(status__in=Report.OPEN_STATUSES)
        elif data["status"]:
            qs = qs.filter(status=data["status"])
        if data["category"]:
            qs = qs.filter(category=data["category"])
        if data["ward"]:
            qs = qs.filter(ward=data["ward"])
        if data["channel"]:
            qs = qs.filter(channel=data["channel"])
        if data["triage"]:
            qs = qs.filter(needs_triage=True)
        if data["grouped"]:
            qs = qs.filter(duplicate_of__isnull=True)

    qs = qs.annotate(group_size=Count("duplicates")).order_by("-created_at")
    page = Paginator(qs, 25).get_page(request.GET.get("page"))

    week_ago = timezone.now() - timedelta(days=7)
    roots = base.filter(duplicate_of__isnull=True)
    resolved = roots.filter(status=Report.Status.RESOLVED, resolved_at__isnull=False)
    avg_resolution = resolved.aggregate(avg=Avg(ExpressionWrapper(F("resolved_at") - F("created_at"), output_field=DurationField())))["avg"]
    summary = {
        "open": roots.filter(status__in=Report.OPEN_STATUSES).count(),
        "triage": base.filter(needs_triage=True).count(),
        "new_this_week": base.filter(created_at__gte=week_ago).count(),
        "resolved_this_week": roots.filter(resolved_at__gte=week_ago).count(),
        "avg_resolution_days": round(avg_resolution.total_seconds() / 86400, 1) if avg_resolution else None,
    }
    query = params.copy()
    query.pop("page", None)
    return render(
        request,
        "staff/dashboard.html",
        {
            "form": form,
            "page": page,
            "summary": summary,
            "department": user_department(request.user),
            "querystring": query.urlencode(),
        },
    )


@staff_required
def report_detail(request, reference):
    report = _get_report(request, reference)
    return render(
        request,
        "staff/report_detail.html",
        {
            "report": report,
            "updates": report.updates.select_related("created_by"),
            "duplicates": report.duplicates.select_related("ward"),
            "photos": report.attachments.all(),
            "notifications": report.notifications.all()[:10],
            "status_form": StatusForm(initial={"status": report.status}),
            "category_form": CategoryForm(initial={"category": report.category}),
            "assign_form": AssignForm(department=report.department, initial={"assignee": report.assigned_to}),
            "duplicate_form": DuplicateForm(report=report),
        },
    )


@staff_required
@require_POST
def change_status(request, reference):
    report = _get_report(request, reference)
    if report.duplicate_of_id:
        messages.error(request, f"This report is grouped with {report.duplicate_of.reference}. Update that report instead.")
        return redirect("staff:report_detail", reference=reference)
    form = StatusForm(request.POST)
    if form.is_valid():
        intake.update_status(
            report,
            form.cleaned_data["status"],
            note=form.cleaned_data["note"],
            user=request.user,
            is_public=form.cleaned_data["is_public"],
            notify=form.cleaned_data["notify"],
        )
        extra = report.duplicates.count()
        suffix = f" and {extra} grouped report{'s' if extra != 1 else ''}" if extra else ""
        messages.success(request, f"Status updated to {report.get_status_display()} for {report.reference}{suffix}.")
    else:
        messages.error(request, "Choose a valid status.")
    return redirect("staff:report_detail", reference=reference)


@staff_required
@require_POST
def change_category(request, reference):
    report = _get_report(request, reference)
    form = CategoryForm(request.POST)
    if form.is_valid():
        intake.recategorise(report, form.cleaned_data["category"], user=request.user)
        messages.success(request, f"Category set to {report.category}. Routed to {report.department}.")
    # The report may now belong to another department and be hidden from this user.
    if not visible_reports(request.user).filter(pk=report.pk).exists():
        return redirect("staff:dashboard")
    return redirect("staff:report_detail", reference=reference)


@staff_required
@require_POST
def assign_report(request, reference):
    report = _get_report(request, reference)
    form = AssignForm(request.POST, department=report.department)
    if form.is_valid():
        intake.assign(report, form.cleaned_data["assignee"], user=request.user)
        messages.success(request, f"Assigned to {form.cleaned_data['assignee'].get_full_name() or form.cleaned_data['assignee']}.")
    else:
        messages.error(request, "Choose a staff member.")
    return redirect("staff:report_detail", reference=reference)


@staff_required
@require_POST
def group_report(request, reference):
    report = _get_report(request, reference)
    form = DuplicateForm(request.POST, report=report)
    if form.is_valid():
        intake.link_duplicate(report, form.cleaned_data["original"], user=request.user)
        messages.success(request, f"Grouped with {report.duplicate_of.reference}.")
    else:
        messages.error(request, " ".join(form.errors.get("original", ["Enter a valid reference."])))
    return redirect("staff:report_detail", reference=reference)


@staff_required
@require_POST
def ungroup_report(request, reference):
    report = _get_report(request, reference)
    intake.unlink_duplicate(report, user=request.user)
    messages.success(request, f"{report.reference} is now handled as a separate report.")
    return redirect("staff:report_detail", reference=reference)
