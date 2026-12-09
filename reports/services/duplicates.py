"""Grouping of repeated reports of the same fault.

A new report is linked to an earlier one when both are in the same category,
the earlier one is still open and was made within DUPLICATE_WINDOW_DAYS, and

* both have map positions within DUPLICATE_RADIUS_METRES of each other, or
* neither position is available to compare, they are in the same ward and
  their landmark descriptions share most of their words.

Staff can unlink a wrongly grouped report from the dashboard.
"""

import math
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from .language import tokenize

EARTH_RADIUS_M = 6_371_000
STOP = {"the", "a", "at", "near", "opposite", "next", "to", "by", "road", "street", "rd", "st",
        "karibu", "na", "ya", "kwa", "mtaa", "barabara", "stage"}


def haversine_m(lat1, lon1, lat2, lon2):
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlmb = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlmb / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(a))


def _place_words(text):
    return {t for t in tokenize(text) if t not in STOP and len(t) > 2}


def landmark_similarity(a, b):
    wa, wb = _place_words(a), _place_words(b)
    if not wa or not wb:
        return 0.0
    return len(wa & wb) / len(wa | wb)


def find_duplicate(report):
    """Return the earliest open report that ``report`` repeats, or None."""
    from reports.models import Report

    if not report.category_id:
        return None

    since = timezone.now() - timedelta(days=settings.DUPLICATE_WINDOW_DAYS)
    candidates = (
        Report.objects.filter(
            category_id=report.category_id,
            status__in=Report.OPEN_STATUSES,
            created_at__gte=since,
            duplicate_of__isnull=True,
        )
        .exclude(pk=report.pk)
        .order_by("created_at")
    )

    radius = settings.DUPLICATE_RADIUS_METRES
    for candidate in candidates:
        if report.has_location and candidate.has_location:
            if haversine_m(report.latitude, report.longitude, candidate.latitude, candidate.longitude) <= radius:
                return candidate
        elif report.ward_id and report.ward_id == candidate.ward_id:
            if landmark_similarity(report.location_text, candidate.location_text) >= 0.5:
                return candidate
    return None
