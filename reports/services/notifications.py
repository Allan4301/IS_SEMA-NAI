"""Outgoing SMS to residents through Africa's Talking (proposal Section 3.5.3).

Messages are kept to a single SMS segment where possible to limit cost. The
backend is chosen with the SMS_BACKEND setting:

* ``console`` (default): log the message and mark it sent. For development.
* ``africastalking``: send through the Africa's Talking SMS API. Use
  AFRICASTALKING_USERNAME=sandbox with a sandbox key while testing.
"""

import logging
import re

from django.conf import settings
from django.utils import timezone

logger = logging.getLogger(__name__)

MESSAGES = {
    "received": {
        "en": "Sema Nai: Report received. Ref {ref}. Category: {category}. Reply STATUS {ref} to check progress.",
        "sw": "Sema Nai: Ripoti imepokelewa. Nambari {ref}. Aina: {category}. Tuma HALI {ref} kujua maendeleo.",
    },
    "received_duplicate": {
        "en": "Sema Nai: Report received. Ref {ref}. This fault was already reported and is being handled. We will update you.",
        "sw": "Sema Nai: Ripoti imepokelewa. Nambari {ref}. Tatizo hili limesharipotiwa na linashughulikiwa. Tutakujulisha.",
    },
    "received_triage": {
        "en": "Sema Nai: Report received. Ref {ref}. Our staff will review it and send it to the right department.",
        "sw": "Sema Nai: Ripoti imepokelewa. Nambari {ref}. Wafanyakazi wetu wataikagua na kuituma kwa idara husika.",
    },
    "status": {
        "en": "Sema Nai: Ref {ref} is now {status}.{note}",
        "sw": "Sema Nai: Nambari {ref} sasa iko {status}.{note}",
    },
    "status_lookup": {
        "en": "Sema Nai: Ref {ref} ({category}, {ward}) is {status}. Last update {updated}.",
        "sw": "Sema Nai: Nambari {ref} ({category}, {ward}) iko {status}. Ilisasishwa {updated}.",
    },
    "not_found": {
        "en": "Sema Nai: We could not find report {ref}. Check the number and try again.",
        "sw": "Sema Nai: Hatukupata ripoti {ref}. Hakikisha nambari na ujaribu tena.",
    },
    "help": {
        "en": "Sema Nai: Describe the problem and place, e.g. 'Street light off at Kenol stage, Kayole North'. To check a report send STATUS SN-XXXXXX.",
        "sw": "Sema Nai: Eleza tatizo na mahali, mfano 'Taa haiwaki Kenol stage, Kayole North'. Kujua hali tuma HALI SN-XXXXXX.",
    },
    "too_short": {
        "en": "Sema Nai: Please describe the problem and where it is, e.g. 'Garbage not collected at Muthurwa market'.",
        "sw": "Sema Nai: Tafadhali eleza tatizo na mahali, mfano 'Taka hazijazolewa soko la Muthurwa'.",
    },
}

STATUS_WORDS = {
    "received": {"en": "received", "sw": "imepokelewa"},
    "assigned": {"en": "assigned to a team", "sw": "imekabidhiwa timu"},
    "in_progress": {"en": "in progress", "sw": "inashughulikiwa"},
    "resolved": {"en": "resolved", "sw": "imetatuliwa"},
    "closed": {"en": "closed", "sw": "imefungwa"},
}

KENYA_PHONE_RE = re.compile(r"^(?:\+?254|0)?([17]\d{8})$")


def normalise_phone(raw):
    """Return a Kenyan mobile number in +2547XXXXXXXX form, or None."""
    digits = re.sub(r"[\s\-()]", "", raw or "")
    match = KENYA_PHONE_RE.match(digits)
    return f"+254{match.group(1)}" if match else None


def render(key, language, **values):
    language = language if language in ("en", "sw") else "en"
    return MESSAGES[key][language].format(**values)


def status_word(status, language):
    return STATUS_WORDS.get(status, {}).get(language, status)


class ConsoleBackend:
    def send(self, recipient, message):
        logger.info("SMS to %s: %s", recipient, message)
        return {"id": "console", "ok": True}


class AfricasTalkingBackend:
    def __init__(self):
        from africastalking.SMS import SMSService

        self.service = SMSService(settings.AFRICASTALKING_USERNAME, settings.AFRICASTALKING_API_KEY)

    def send(self, recipient, message):
        response = self.service.send(message, [recipient], sender_id=settings.AFRICASTALKING_SENDER_ID)
        recipients = (response or {}).get("SMSMessageData", {}).get("Recipients", [])
        first = recipients[0] if recipients else {}
        ok = first.get("status") == "Success"
        return {"id": first.get("messageId", ""), "ok": ok, "error": "" if ok else str(response)}


def get_backend():
    if settings.SMS_BACKEND == "africastalking":
        return AfricasTalkingBackend()
    return ConsoleBackend()


def send_sms(recipient, message, report=None):
    """Send one SMS and record it as a Notification."""
    from reports.models import Notification

    notification = Notification.objects.create(report=report, recipient=recipient, message=message)
    try:
        result = get_backend().send(recipient, message)
    except Exception as exc:  # Gateway errors must not break report intake.
        logger.exception("SMS to %s failed", recipient)
        notification.state = Notification.State.FAILED
        notification.error = str(exc)
    else:
        notification.provider_message_id = result.get("id", "")
        if result.get("ok"):
            notification.state = Notification.State.SENT
            notification.sent_at = timezone.now()
        else:
            notification.state = Notification.State.FAILED
            notification.error = result.get("error", "")
    notification.save()
    return notification


def notify_reporter(report, key, **values):
    """Send a templated message to the report's resident, if they gave a phone number."""
    reporter = report.reporter
    if not reporter or not reporter.phone:
        return None
    language = reporter.preferred_language or report.language
    category = report.category.localised_name(language) if report.category else "-"
    message = render(key, language, ref=report.reference, category=category, **values)
    return send_sms(reporter.phone, message, report=report)


def notify_status_change(report, note=""):
    reporter = report.reporter
    language = (reporter.preferred_language if reporter else None) or report.language
    note_text = f" {note}" if note else ""
    return notify_reporter(report, "status", status=status_word(report.status, language), note=note_text)
