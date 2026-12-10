from django.test import override_settings
from django.urls import reverse

from reports.models import IncomingSMS, Notification, Report, Ward
from reports.services import intake

from .base import SeededTestCase


class IncomingSMSTests(SeededTestCase):
    url = reverse("sms:incoming")

    def post(self, text, sender="+254712345678", gateway_id="ATXid_1", **extra):
        return self.client.post(self.url, {"from": sender, "to": "22384", "text": text, "id": gateway_id}, **extra)

    def test_sms_creates_report_with_ward_and_replies(self):
        response = self.post("Taa haiwaki Kenol stage, Kayole North. Ni giza tangu wiki iliyopita")
        self.assertEqual(response.status_code, 200)
        report = Report.objects.get()
        self.assertEqual(report.channel, Report.Channel.SMS)
        self.assertEqual(report.ward, Ward.objects.get(name="Kayole North"))
        self.assertEqual(report.category.slug, "street-light")
        self.assertEqual(report.reporter.phone, "+254712345678")
        reply = Notification.objects.get()
        self.assertIn(report.reference, reply.message)
        self.assertIn("Ripoti imepokelewa", reply.message)
        self.assertEqual(IncomingSMS.objects.get().report, report)

    def test_retried_message_is_ignored(self):
        self.post("Garbage not collected at Muthurwa market for weeks")
        self.post("Garbage not collected at Muthurwa market for weeks")
        self.assertEqual(Report.objects.count(), 1)

    def test_status_lookup(self):
        report = intake.create_report(description="Pothole on the main road in Kangemi", notify=False)
        self.post(f"STATUS {report.reference}", gateway_id="ATXid_2")
        reply = Notification.objects.latest("created_at")
        self.assertIn(report.reference, reply.message)
        self.assertIn("received", reply.message)
        self.assertEqual(Report.objects.count(), 1)

    def test_status_lookup_in_swahili(self):
        report = intake.create_report(description="Pothole on the main road in Kangemi", notify=False)
        self.post(f"hali {report.reference.lower()}", gateway_id="ATXid_3")
        self.assertIn("imepokelewa", Notification.objects.latest("created_at").message)

    def test_unknown_reference(self):
        self.post("STATUS SN-ZZZZZZ", gateway_id="ATXid_4")
        self.assertIn("could not find", Notification.objects.get().message)

    def test_help_and_short_messages_do_not_create_reports(self):
        self.post("help", gateway_id="ATXid_5")
        self.post("taa", gateway_id="ATXid_6")
        self.assertEqual(Report.objects.count(), 0)
        self.assertEqual(Notification.objects.count(), 2)

    def test_get_not_allowed(self):
        self.assertEqual(self.client.get(self.url).status_code, 405)

    @override_settings(SMS_CALLBACK_TOKEN="s3cret")
    def test_token_required_when_configured(self):
        self.assertEqual(self.post("Garbage not collected at the market").status_code, 403)
        ok = self.client.post(
            self.url + "?token=s3cret", {"from": "+254712345678", "text": "Garbage not collected at the market", "id": "x"}
        )
        self.assertEqual(ok.status_code, 200)

    def test_delivery_report_marks_failure(self):
        n = Notification.objects.create(recipient="+254712345678", message="x", state="sent", provider_message_id="ATX9")
        self.client.post(reverse("sms:delivery"), {"id": "ATX9", "status": "Failed", "failureReason": "InsufficientCredit"})
        n.refresh_from_db()
        self.assertEqual(n.state, "failed")
        self.assertEqual(n.error, "InsufficientCredit")
