"""
Data model for Sema Nai.

Follows the entities named in the proposal (Section 3.4): Report, Reporter
(the resident), Category, Department, Ward, StatusUpdate, Attachment,
StaffProfile (extends Django's User) and Notification.
"""

from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class Language(models.TextChoices):
    ENGLISH = "en", _("English")
    SWAHILI = "sw", _("Kiswahili")


class Department(models.Model):
    """A county department responsible for one or more categories."""

    name = models.CharField(max_length=120, unique=True)
    slug = models.SlugField(unique=True)
    description = models.TextField(blank=True)
    contact_email = models.EmailField(blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Category(models.Model):
    """A type of service problem, routed to a department."""

    name = models.CharField(max_length=120, unique=True)
    name_sw = models.CharField("name (Swahili)", max_length=120, blank=True)
    slug = models.SlugField(unique=True)
    department = models.ForeignKey(Department, on_delete=models.PROTECT, related_name="categories")
    keywords_en = models.TextField(
        "English keywords", blank=True, help_text="Comma-separated words or phrases used by the rule-based classifier."
    )
    keywords_sw = models.TextField(
        "Swahili / Sheng keywords", blank=True, help_text="Comma-separated words or phrases used by the rule-based classifier."
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "categories"

    def __str__(self):
        return self.name

    def localised_name(self, language):
        return self.name_sw if language == Language.SWAHILI and self.name_sw else self.name

    def keyword_list(self):
        raw = f"{self.keywords_en},{self.keywords_sw}"
        return [k.strip().lower() for k in raw.split(",") if k.strip()]


class Ward(models.Model):
    """One of Nairobi's 85 electoral wards."""

    name = models.CharField(max_length=120)
    sub_county = models.CharField(max_length=120)
    slug = models.SlugField(unique=True)
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["name", "sub_county"], name="unique_ward_in_sub_county")]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("ward_detail", args=[self.slug])


class Reporter(models.Model):
    """A resident who has submitted at least one report.

    Only the details needed to send updates are kept: a phone number for SMS
    and an optional name.
    """

    phone = models.CharField(max_length=20, unique=True, null=True, blank=True)
    name = models.CharField(max_length=120, blank=True)
    preferred_language = models.CharField(max_length=2, choices=Language.choices, default=Language.ENGLISH)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name or self.masked_phone or f"Reporter {self.pk}"

    @property
    def masked_phone(self):
        if not self.phone:
            return ""
        return f"{self.phone[:6]}***{self.phone[-2:]}"


class Report(models.Model):
    class Channel(models.TextChoices):
        WEB = "web", _("Web")
        SMS = "sms", _("SMS")

    class Status(models.TextChoices):
        RECEIVED = "received", _("Received")
        ASSIGNED = "assigned", _("Assigned")
        IN_PROGRESS = "in_progress", _("In progress")
        RESOLVED = "resolved", _("Resolved")
        CLOSED = "closed", _("Closed")

    OPEN_STATUSES = [Status.RECEIVED, Status.ASSIGNED, Status.IN_PROGRESS]

    reference = models.CharField(max_length=12, unique=True, editable=False)
    channel = models.CharField(max_length=3, choices=Channel.choices, default=Channel.WEB)
    description = models.TextField()
    language = models.CharField(max_length=2, choices=Language.choices, default=Language.ENGLISH)

    category = models.ForeignKey(Category, on_delete=models.SET_NULL, null=True, blank=True, related_name="reports")
    department = models.ForeignKey(
        Department, on_delete=models.SET_NULL, null=True, blank=True, related_name="reports"
    )
    classification_confidence = models.FloatField(null=True, blank=True)
    classification_method = models.CharField(max_length=20, blank=True)
    needs_triage = models.BooleanField(
        default=False, help_text="Category could not be assigned with confidence; a staff member must check it."
    )

    ward = models.ForeignKey(Ward, on_delete=models.SET_NULL, null=True, blank=True, related_name="reports")
    location_text = models.CharField("landmark or street", max_length=255, blank=True)
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)

    status = models.CharField(max_length=12, choices=Status.choices, default=Status.RECEIVED)
    duplicate_of = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="duplicates",
        help_text="The first report of the same fault. Status changes on it are passed on to this report.",
    )

    reporter = models.ForeignKey(Reporter, on_delete=models.SET_NULL, null=True, blank=True, related_name="reports")
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_reports",
    )

    created_at = models.DateTimeField(default=timezone.now, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "category"]),
            models.Index(fields=["ward", "status"]),
        ]

    def __str__(self):
        return self.reference

    def get_absolute_url(self):
        return reverse("track_report", args=[self.reference])

    @property
    def is_open(self):
        return self.status in self.OPEN_STATUSES

    @property
    def has_location(self):
        return self.latitude is not None and self.longitude is not None

    @property
    def root(self):
        """The first report of this fault (itself if it is not a duplicate)."""
        report, seen = self, set()
        while report.duplicate_of_id and report.pk not in seen:
            seen.add(report.pk)
            report = report.duplicate_of
        return report

    def short_description(self, length=80):
        text = " ".join(self.description.split())
        return text if len(text) <= length else text[: length - 1] + "…"


def attachment_path(instance, filename):
    return f"reports/{instance.report.reference}/{filename}"


class Attachment(models.Model):
    report = models.ForeignKey(Report, on_delete=models.CASCADE, related_name="attachments")
    image = models.ImageField(upload_to=attachment_path)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Photo for {self.report.reference}"


class StatusUpdate(models.Model):
    """One entry in a report's history."""

    report = models.ForeignKey(Report, on_delete=models.CASCADE, related_name="updates")
    status = models.CharField(max_length=12, choices=Report.Status.choices)
    note = models.TextField(blank=True)
    is_public = models.BooleanField(default=True, help_text="Shown to the resident and on the public tracking page.")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["created_at", "pk"]

    def __str__(self):
        return f"{self.report.reference}: {self.get_status_display()}"


class Notification(models.Model):
    """An SMS sent (or attempted) to a resident."""

    class State(models.TextChoices):
        QUEUED = "queued", "Queued"
        SENT = "sent", "Sent"
        FAILED = "failed", "Failed"

    report = models.ForeignKey(Report, on_delete=models.CASCADE, related_name="notifications", null=True, blank=True)
    recipient = models.CharField(max_length=20)
    message = models.TextField()
    state = models.CharField(max_length=10, choices=State.choices, default=State.QUEUED)
    provider_message_id = models.CharField(max_length=100, blank=True)
    error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"SMS to {self.recipient} ({self.state})"


class IncomingSMS(models.Model):
    """Raw log of every message received from the SMS gateway."""

    sender = models.CharField(max_length=20)
    recipient = models.CharField(max_length=20, blank=True)
    text = models.TextField(blank=True)
    gateway_id = models.CharField(max_length=100, blank=True, db_index=True)
    received_at = models.DateTimeField(auto_now_add=True)
    report = models.ForeignKey(Report, on_delete=models.SET_NULL, null=True, blank=True, related_name="incoming_sms")

    class Meta:
        ordering = ["-received_at"]
        verbose_name = "incoming SMS"
        verbose_name_plural = "incoming SMS"

    def __str__(self):
        return f"From {self.sender} at {self.received_at:%Y-%m-%d %H:%M}"


class StaffProfile(models.Model):
    """Links a county staff user to the department whose reports they handle."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="staff_profile")
    department = models.ForeignKey(Department, on_delete=models.SET_NULL, null=True, blank=True, related_name="staff")
    phone = models.CharField(max_length=20, blank=True)

    def __str__(self):
        return f"{self.user.get_username()} ({self.department or 'all departments'})"
