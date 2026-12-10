"""Callbacks from the Africa's Talking SMS gateway.

Register these URLs in the Africa's Talking dashboard (SMS > Callback URLs):

* Incoming messages: https://<host>/sms/incoming/?token=<SMS_CALLBACK_TOKEN>
* Delivery reports:  https://<host>/sms/delivery/?token=<SMS_CALLBACK_TOKEN>

Africa's Talking posts form-encoded fields: from, to, text, date, id, linkId
for incoming messages, and id, status, failureReason for delivery reports.
"""

import hmac
import logging

from django.conf import settings
from django.http import HttpResponse, HttpResponseForbidden
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from .models import IncomingSMS, Notification
from .services.intake import handle_incoming_sms

logger = logging.getLogger(__name__)


def _authorised(request):
    expected = settings.SMS_CALLBACK_TOKEN
    if not expected:
        return True
    return hmac.compare_digest(request.GET.get("token", ""), expected)


@csrf_exempt
@require_POST
def incoming(request):
    if not _authorised(request):
        return HttpResponseForbidden("Invalid token")

    sender = request.POST.get("from", "").strip()
    text = request.POST.get("text", "")
    gateway_id = request.POST.get("id", "")
    if not sender:
        return HttpResponse("Missing sender", status=400)

    # Gateways retry on timeouts; ignore a message we have already handled.
    if gateway_id and IncomingSMS.objects.filter(gateway_id=gateway_id).exists():
        return HttpResponse("OK")

    log = IncomingSMS.objects.create(
        sender=sender, recipient=request.POST.get("to", ""), text=text, gateway_id=gateway_id
    )
    try:
        report, _reply = handle_incoming_sms(sender, text)
    except Exception:
        logger.exception("Could not process SMS %s", gateway_id)
        return HttpResponse("Error", status=500)
    if report:
        log.report = report
        log.save(update_fields=["report"])
    return HttpResponse("OK")


@csrf_exempt
@require_POST
def delivery_report(request):
    if not _authorised(request):
        return HttpResponseForbidden("Invalid token")
    message_id = request.POST.get("id", "")
    status = request.POST.get("status", "")
    if message_id:
        notification = Notification.objects.filter(provider_message_id=message_id).first()
        if notification and status in {"Failed", "Rejected"}:
            notification.state = Notification.State.FAILED
            notification.error = request.POST.get("failureReason", status)
            notification.save(update_fields=["state", "error"])
    return HttpResponse("OK")
