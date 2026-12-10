"""Core report-handling logic shared by the web form, the SMS channel and the
staff dashboard (the "application tier" in proposal Section 3.4.5).

Life of a report: received -> language detected -> categorised -> routed to
a department -> checked for duplicates -> reference issued -> resident
notified -> status updates until resolved.
"""

import re

from django.db import transaction
from django.utils import timezone

from reports.models import Attachment, Category, Report, Reporter, StatusUpdate, Ward

from . import notifications
from .classifier import classify
from .duplicates import find_duplicate
from .language import detect_language
from .references import generate_reference, normalise_reference

# Ward names that are also common words in a description; matched only when
# written as "<name> ward".
AMBIGUOUS_WARD_WORDS = {"hospital", "harambee", "airbase", "california", "embakasi", "kasarani", "utalii"}


def get_or_create_reporter(phone=None, name="", language="en"):
    phone = notifications.normalise_phone(phone) if phone else None
    if not phone:
        if name:
            return Reporter.objects.create(name=name, preferred_language=language)
        return None
    reporter, created = Reporter.objects.get_or_create(
        phone=phone, defaults={"name": name, "preferred_language": language}
    )
    if not created:
        changed = False
        if name and not reporter.name:
            reporter.name, changed = name, True
        if reporter.preferred_language != language:
            reporter.preferred_language, changed = language, True
        if changed:
            reporter.save()
    return reporter


def detect_ward(text):
    """Find a Nairobi ward named in free text (used for SMS reports)."""
    lowered = " ".join(re.findall(r"[a-z0-9']+", (text or "").lower()))
    options = []
    for ward in Ward.objects.all():
        for part in re.split(r"[/]", ward.name):
            key = " ".join(re.findall(r"[a-z0-9']+", part.lower()))
            if key:
                options.append((key, ward))
    # Longest names first so "kayole north" wins over "kayole".
    for key, ward in sorted(options, key=lambda kv: len(kv[0]), reverse=True):
        pattern = rf"\b{re.escape(key)} ward\b" if key in AMBIGUOUS_WARD_WORDS else rf"\b{re.escape(key)}\b"
        if re.search(pattern, lowered):
            return ward
    return None


@transaction.atomic
def create_report(
    *,
    description,
    channel=Report.Channel.WEB,
    ward=None,
    location_text="",
    latitude=None,
    longitude=None,
    category=None,
    phone=None,
    name="",
    language=None,
    photo=None,
    notify=True,
):
    """Create a report, categorise, route and group it, and notify the resident."""
    description = description.strip()
    language = language or detect_language(description)

    report = Report(
        reference=generate_reference(exists=lambda ref: Report.objects.filter(reference=ref).exists()),
        channel=channel,
        description=description,
        language=language,
        ward=ward,
        location_text=location_text.strip(),
        latitude=latitude,
        longitude=longitude,
        reporter=get_or_create_reporter(phone, name, language),
    )

    if category is not None:
        # Resident picked a category on the web form.
        report.category = category
        report.classification_method = "resident"
        report.classification_confidence = 1.0
    else:
        result = classify(description)
        report.classification_method = result.method
        report.classification_confidence = result.confidence
        if result.is_confident():
            report.category = Category.objects.filter(slug=result.category_slug, is_active=True).first()
    report.needs_triage = report.category is None
    report.department = report.category.department if report.category else None
    report.save()

    if photo:
        Attachment.objects.create(report=report, image=photo)

    StatusUpdate.objects.create(report=report, status=Report.Status.RECEIVED)

    original = find_duplicate(report)
    if original:
        link_duplicate(report, original, notify=False)

    if notify:
        if report.needs_triage:
            notifications.notify_reporter(report, "received_triage")
        elif report.duplicate_of_id:
            notifications.notify_reporter(report, "received_duplicate")
        else:
            notifications.notify_reporter(report, "received")
    return report


def link_duplicate(report, original, user=None, notify=True):
    """Group ``report`` under ``original`` (or its root) and copy its status."""
    root = original.root
    if root.pk == report.pk:
        raise ValueError("A report cannot be a duplicate of itself.")
    report.duplicate_of = root
    report.category = root.category
    report.department = root.department
    report.needs_triage = False
    report.status = root.status
    report.assigned_to = root.assigned_to
    report.save()
    # Any reports already grouped under this one move to the new root.
    report.duplicates.update(duplicate_of=root)
    StatusUpdate.objects.create(
        report=report,
        status=report.status,
        note=f"Grouped with earlier report {root.reference} of the same fault.",
        created_by=user,
    )
    if notify:
        notifications.notify_reporter(report, "received_duplicate")
    return report


def unlink_duplicate(report, user=None):
    if not report.duplicate_of_id:
        return report
    previous = report.duplicate_of.reference
    report.duplicate_of = None
    report.save()
    StatusUpdate.objects.create(
        report=report, status=report.status, note=f"Separated from report {previous}.", is_public=False, created_by=user
    )
    return report


@transaction.atomic
def update_status(report, status, *, note="", user=None, is_public=True, notify=True):
    """Change a report's status, record it, and pass it to grouped duplicates."""
    affected = [report, *report.duplicates.all()]
    for item in affected:
        item.status = status
        item.resolved_at = timezone.now() if status == Report.Status.RESOLVED else None
        item.save(update_fields=["status", "resolved_at", "updated_at"])
        StatusUpdate.objects.create(report=item, status=status, note=note, is_public=is_public, created_by=user)
        if notify:
            notifications.notify_status_change(item, note=note if is_public else "")
    return report


@transaction.atomic
def recategorise(report, category, user=None):
    """Set the category by hand (manual triage) and route to its department."""
    report.category = category
    report.department = category.department
    report.needs_triage = False
    report.classification_method = "staff"
    report.classification_confidence = 1.0
    report.save()
    report.duplicates.update(category=category, department=category.department)
    StatusUpdate.objects.create(
        report=report,
        status=report.status,
        note=f"Category set to {category.name} ({category.department.name}).",
        is_public=False,
        created_by=user,
    )
    if not report.duplicate_of_id:
        original = find_duplicate(report)
        if original and original.created_at < report.created_at:
            link_duplicate(report, original, user=user, notify=False)
    return report


@transaction.atomic
def assign(report, staff_user, user=None):
    report.assigned_to = staff_user
    report.save(update_fields=["assigned_to", "updated_at"])
    report.duplicates.update(assigned_to=staff_user)
    if report.status == Report.Status.RECEIVED:
        update_status(report, Report.Status.ASSIGNED, note="", user=user)
    return report


# --- SMS ------------------------------------------------------------------

STATUS_COMMANDS = {"status": "en", "hali": "sw"}
HELP_COMMANDS = {"help": "en", "msaada": "sw", "info": "en"}
MIN_REPORT_WORDS = 3


def handle_incoming_sms(sender, text):
    """Process one incoming SMS and return the reply that was sent."""
    text = (text or "").strip()
    first = text.split(maxsplit=1)[0].lower() if text else ""
    language = STATUS_COMMANDS.get(first) or HELP_COMMANDS.get(first) or detect_language(text)
    phone = notifications.normalise_phone(sender) or sender

    if first in STATUS_COMMANDS:
        ref = normalise_reference(text)
        report = Report.objects.filter(reference=ref).select_related("category", "ward").first() if ref else None
        if report is None:
            message = notifications.render("not_found", language, ref=ref or text[len(first):].strip() or "?")
        else:
            message = notifications.render(
                "status_lookup",
                language,
                ref=report.reference,
                category=report.category.localised_name(language) if report.category else "-",
                ward=report.ward.name if report.ward else "-",
                status=notifications.status_word(report.status, language),
                updated=timezone.localtime(report.updated_at).strftime("%d %b"),
            )
        notifications.send_sms(phone, message, report=report)
        return None, message

    if first in HELP_COMMANDS or not text:
        message = notifications.render("help", language)
        notifications.send_sms(phone, message)
        return None, message

    if first in {"report", "ripoti"}:
        text = text[len(first):].strip()

    if len(text.split()) < MIN_REPORT_WORDS:
        message = notifications.render("too_short", language)
        notifications.send_sms(phone, message)
        return None, message

    report = create_report(
        description=text,
        channel=Report.Channel.SMS,
        ward=detect_ward(text),
        phone=phone,
        language=language,
    )
    last = report.notifications.order_by("-created_at").first()
    return report, last.message if last else ""
