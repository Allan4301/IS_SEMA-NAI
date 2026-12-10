import io

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image

from reports.models import Category, Department, Report, StaffProfile, Ward
from reports.services import intake

from .base import SeededTestCase


def tiny_png():
    buf = io.BytesIO()
    Image.new("RGB", (4, 4), "yellow").save(buf, "PNG")
    return SimpleUploadedFile("photo.png", buf.getvalue(), content_type="image/png")


class PublicViewTests(SeededTestCase):
    def setUp(self):
        self.ward = Ward.objects.get(name="Kilimani")

    def test_pages_load(self):
        for name in ["home", "report_new", "track", "wards"]:
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 200)
        self.assertEqual(self.client.get(self.ward.get_absolute_url()).status_code, 200)

    def test_swahili_interface(self):
        response = self.client.get(reverse("home"), HTTP_ACCEPT_LANGUAGE="sw")
        self.assertContains(response, "Ripoti tatizo")

    def test_submit_report_with_photo_and_pin(self):
        response = self.client.post(
            reverse("report_new"),
            {
                "description": "Garbage has not been collected near Yaya Centre for two weeks",
                "ward": self.ward.pk,
                "location_text": "Yaya Centre",
                "latitude": "-1.2925",
                "longitude": "36.7838",
                "phone": "0712 345 678",
                "photo": tiny_png(),
            },
        )
        report = Report.objects.get()
        self.assertRedirects(response, reverse("report_created", args=[report.reference]))
        self.assertEqual(report.category.slug, "garbage")
        self.assertEqual(report.attachments.count(), 1)
        page = self.client.get(response.url)
        self.assertContains(page, report.reference)

    def test_pin_outside_nairobi_rejected(self):
        response = self.client.post(
            reverse("report_new"),
            {"description": "Street light not working at all", "ward": self.ward.pk, "latitude": "-4.04", "longitude": "39.66"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Report.objects.count(), 0)

    def test_invalid_phone_rejected(self):
        response = self.client.post(
            reverse("report_new"),
            {"description": "Street light not working at all", "ward": self.ward.pk, "phone": "12345"},
        )
        self.assertContains(response, "Kenyan mobile number")

    def test_confirmation_page_only_for_submitter(self):
        report = intake.create_report(description="Pothole on Argwings Kodhek road", ward=self.ward, notify=False)
        response = self.client.get(reverse("report_created", args=[report.reference]))
        self.assertRedirects(response, report.get_absolute_url())

    def test_tracking_hides_phone_and_internal_notes(self):
        report = intake.create_report(
            description="Pothole on Argwings Kodhek road", ward=self.ward, phone="0712345678", notify=False
        )
        intake.update_status(report, Report.Status.IN_PROGRESS, note="Crew booked", notify=False)
        intake.update_status(report, Report.Status.IN_PROGRESS, note="Internal: budget", is_public=False, notify=False)
        response = self.client.get(report.get_absolute_url())
        self.assertContains(response, "Crew booked")
        self.assertNotContains(response, "Internal: budget")
        self.assertNotContains(response, "712345678")

    def test_track_form_redirects_and_unknown_reference(self):
        report = intake.create_report(description="Pothole on Argwings Kodhek road", notify=False)
        response = self.client.get(reverse("track"), {"reference": report.reference.lower().replace("-", " ")})
        self.assertRedirects(response, report.get_absolute_url())
        response = self.client.get(reverse("track_report", args=["SN-ZZZZZZ"]))
        self.assertRedirects(response, reverse("track"))

    def test_geojson_has_no_personal_data(self):
        intake.create_report(
            description="Pothole on Argwings Kodhek road", ward=self.ward, latitude=-1.29, longitude=36.78,
            phone="0712345678", name="Wanjiru", notify=False,
        )
        response = self.client.get(reverse("reports_geojson"), {"ward": self.ward.slug})
        data = response.json()
        self.assertEqual(len(data["features"]), 1)
        self.assertNotIn("712345678", response.content.decode())
        self.assertNotIn("Wanjiru", response.content.decode())


class StaffViewTests(SeededTestCase):
    def setUp(self):
        User = get_user_model()
        self.lighting = Department.objects.get(slug="street-lighting")
        self.officer = User.objects.create_user("officer", password="pw-test-12345", is_staff=True)
        StaffProfile.objects.create(user=self.officer, department=self.lighting)
        self.desk = User.objects.create_user("desk", password="pw-test-12345", is_staff=True)
        self.light_report = intake.create_report(description="Street light off at Kenol stage", notify=False)
        self.waste_report = intake.create_report(description="Garbage not collected at the market", notify=False)
        self.unclear = intake.create_report(description="Kuna shida hapa tafadhali mtusaidie", notify=False)

    def test_login_required(self):
        response = self.client.get(reverse("staff:dashboard"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response.url)

    def test_department_staff_see_only_their_reports(self):
        self.client.force_login(self.officer)
        response = self.client.get(reverse("staff:dashboard"))
        self.assertContains(response, self.light_report.reference)
        self.assertNotContains(response, self.waste_report.reference)
        detail = self.client.get(reverse("staff:report_detail", args=[self.waste_report.reference]))
        self.assertEqual(detail.status_code, 404)

    def test_desk_staff_see_triage_queue(self):
        self.client.force_login(self.desk)
        response = self.client.get(reverse("staff:dashboard"), {"triage": "on"})
        self.assertContains(response, self.unclear.reference)
        self.assertNotContains(response, self.light_report.reference)

    def test_update_status(self):
        self.client.force_login(self.officer)
        url = reverse("staff:change_status", args=[self.light_report.reference])
        self.client.post(url, {"status": "in_progress", "note": "Crew on the way", "is_public": "on", "notify": "on"})
        self.light_report.refresh_from_db()
        self.assertEqual(self.light_report.status, Report.Status.IN_PROGRESS)
        self.assertEqual(self.light_report.updates.last().created_by, self.officer)

    def test_triage_sets_category(self):
        self.client.force_login(self.desk)
        drainage = Category.objects.get(slug="drainage")
        self.client.post(reverse("staff:change_category", args=[self.unclear.reference]), {"category": drainage.pk})
        self.unclear.refresh_from_db()
        self.assertEqual(self.unclear.department.slug, "drainage")
        self.assertFalse(self.unclear.needs_triage)

    def test_assign_and_group(self):
        self.client.force_login(self.desk)
        self.client.post(reverse("staff:assign", args=[self.light_report.reference]), {"assignee": self.officer.pk})
        self.light_report.refresh_from_db()
        self.assertEqual(self.light_report.assigned_to, self.officer)
        self.assertEqual(self.light_report.status, Report.Status.ASSIGNED)

        other = intake.create_report(description="Street lamp broken somewhere in town", notify=False)
        self.client.post(reverse("staff:group", args=[other.reference]), {"original": self.light_report.reference})
        other.refresh_from_db()
        self.assertEqual(other.duplicate_of, self.light_report)

    def test_detail_page_renders(self):
        self.client.force_login(self.desk)
        response = self.client.get(reverse("staff:report_detail", args=[self.light_report.reference]))
        self.assertContains(response, "Update status")
