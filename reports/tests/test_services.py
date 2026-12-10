from django.test import SimpleTestCase

from reports.models import Category, Report, Ward
from reports.services import intake
from reports.services.classifier import KeywordClassifier, classify
from reports.services.duplicates import haversine_m, landmark_similarity
from reports.services.language import detect_language
from reports.services.notifications import normalise_phone
from reports.services.references import generate_reference, normalise_reference

from .base import SeededTestCase


class LanguageTests(SimpleTestCase):
    def test_swahili(self):
        self.assertEqual(detect_language("Taa za barabarani hazijawaka tangu wiki iliyopita"), "sw")

    def test_english(self):
        self.assertEqual(detect_language("The street light near the school is not working"), "en")

    def test_empty_defaults_to_english(self):
        self.assertEqual(detect_language(""), "en")


class ReferenceTests(SimpleTestCase):
    def test_format(self):
        ref = generate_reference()
        self.assertRegex(ref, r"^SN-[2-9A-HJKMNP-Z]{6}$")

    def test_avoids_existing(self):
        taken = set()
        calls = iter([True, False])
        ref = generate_reference(exists=lambda r: next(calls))
        self.assertNotIn(ref, taken)

    def test_normalise(self):
        self.assertEqual(normalise_reference("status sn 4f7k9q"), "SN-4F7K9Q")
        self.assertEqual(normalise_reference("SN-4F7K9Q"), "SN-4F7K9Q")
        self.assertIsNone(normalise_reference("hello"))


class PhoneTests(SimpleTestCase):
    def test_formats(self):
        for raw in ["0712345678", "+254712345678", "254712345678", "0712 345 678", "0112345678"]:
            self.assertIsNotNone(normalise_phone(raw), raw)
        self.assertEqual(normalise_phone("0712345678"), "+254712345678")
        self.assertIsNone(normalise_phone("12345"))


class DistanceTests(SimpleTestCase):
    def test_haversine(self):
        # About 111 m per 0.001 degree of latitude.
        self.assertAlmostEqual(haversine_m(-1.28, 36.82, -1.281, 36.82), 111, delta=2)

    def test_landmark_similarity(self):
        self.assertGreaterEqual(landmark_similarity("Kenol stage Kayole", "near Kenol stage, Kayole"), 0.5)
        self.assertEqual(landmark_similarity("Muthurwa market", "Yaya centre"), 0)


class ClassifierTests(SeededTestCase):
    cases = [
        ("Street light outside Kenol stage has not worked for two weeks", "street-light"),
        ("Taa haiwaki usiku ni giza tupu", "street-light"),
        ("Garbage has not been collected for three weeks", "garbage"),
        ("Takataka zimejaa mtaa mzima inanuka", "garbage"),
        ("Huge pothole on the road to Kangemi", "pothole"),
        ("Barabara imeharibika mashimo kila mahali", "pothole"),
        ("The drain is blocked and the road floods", "drainage"),
        ("Mfereji umeziba maji yanaingia nyumba", "drainage"),
    ]

    def test_keyword_classifier(self):
        clf = KeywordClassifier.from_database()
        for text, expected in self.cases:
            with self.subTest(text=text):
                self.assertEqual(clf.classify(text).category_slug, expected)

    def test_unclear_text_is_not_confident(self):
        result = classify("Kuna shida hapa tafadhali mtusaidie")
        self.assertFalse(result.is_confident())


class IntakeTests(SeededTestCase):
    def setUp(self):
        self.ward = Ward.objects.get(name="Kayole North")

    def make(self, text="Street light at Kenol stage is off", **kw):
        defaults = dict(description=text, ward=self.ward, location_text="Kenol stage", phone="0712345678")
        defaults.update(kw)
        return intake.create_report(**defaults)

    def test_report_is_categorised_routed_and_notified(self):
        report = self.make(latitude=-1.2706, longitude=36.9131)
        self.assertEqual(report.category.slug, "street-light")
        self.assertEqual(report.department.slug, "street-lighting")
        self.assertFalse(report.needs_triage)
        self.assertEqual(report.status, Report.Status.RECEIVED)
        self.assertEqual(report.updates.count(), 1)
        sms = report.notifications.get()
        self.assertIn(report.reference, sms.message)
        self.assertEqual(sms.recipient, "+254712345678")

    def test_swahili_report_gets_swahili_reply(self):
        report = self.make("Taa haiwaki Kenol stage tangu wiki iliyopita", language=None)
        self.assertEqual(report.language, "sw")
        self.assertIn("Ripoti imepokelewa", report.notifications.get().message)

    def test_unclear_report_goes_to_triage(self):
        report = self.make("Kuna shida hapa tafadhali mtusaidie")
        self.assertIsNone(report.category)
        self.assertTrue(report.needs_triage)
        self.assertIn("wataikagua", report.notifications.get().message)

    def test_resident_chosen_category_is_kept(self):
        category = Category.objects.get(slug="garbage")
        report = self.make("Something is wrong here at the corner", category=category)
        self.assertEqual(report.category, category)
        self.assertEqual(report.classification_method, "resident")

    def test_nearby_report_of_same_fault_is_grouped(self):
        first = self.make(latitude=-1.2706, longitude=36.9131)
        second = self.make("Streetlight not working at Kenol", latitude=-1.2707, longitude=36.9132)
        self.assertEqual(second.duplicate_of, first)
        self.assertIn("already reported", second.notifications.get().message)

    def test_distant_or_different_reports_are_not_grouped(self):
        self.make(latitude=-1.2706, longitude=36.9131)
        far = self.make(latitude=-1.2806, longitude=36.9131)
        other = self.make("Garbage not collected at Kenol stage", latitude=-1.2706, longitude=36.9131)
        self.assertIsNone(far.duplicate_of)
        self.assertIsNone(other.duplicate_of)

    def test_reports_without_pins_group_by_ward_and_landmark(self):
        first = self.make()
        second = self.make("Street lights off near Kenol stage")
        self.assertEqual(second.duplicate_of, first)

    def test_resolved_report_does_not_attract_duplicates(self):
        first = self.make(latitude=-1.2706, longitude=36.9131)
        intake.update_status(first, Report.Status.RESOLVED, notify=False)
        second = self.make(latitude=-1.2706, longitude=36.9131)
        self.assertIsNone(second.duplicate_of)

    def test_status_change_passes_to_duplicates_and_notifies(self):
        first = self.make(latitude=-1.2706, longitude=36.9131)
        second = self.make(latitude=-1.2706, longitude=36.9131, phone="0722000111")
        intake.update_status(first, Report.Status.RESOLVED, note="Bulb replaced.")
        second.refresh_from_db()
        self.assertEqual(second.status, Report.Status.RESOLVED)
        self.assertIsNotNone(second.resolved_at)
        last = second.notifications.order_by("-created_at", "-pk").first()
        self.assertIn("resolved", last.message)
        self.assertIn("Bulb replaced.", last.message)

    def test_recategorise_routes_to_new_department(self):
        report = self.make("Kuna shida hapa tafadhali mtusaidie")
        intake.recategorise(report, Category.objects.get(slug="drainage"))
        self.assertEqual(report.department.slug, "drainage")
        self.assertFalse(report.needs_triage)

    def test_unlink_duplicate(self):
        first = self.make(latitude=-1.2706, longitude=36.9131)
        second = self.make(latitude=-1.2706, longitude=36.9131)
        intake.unlink_duplicate(second)
        self.assertIsNone(second.duplicate_of)
        self.assertEqual(first.duplicates.count(), 0)


class WardDetectionTests(SeededTestCase):
    def test_detects_ward_names(self):
        self.assertEqual(intake.detect_ward("Taa haiwaki Kenol stage, Kayole North").name, "Kayole North")
        self.assertEqual(intake.detect_ward("garbage in dandora area ii").name, "Dandora Area II")
        self.assertEqual(intake.detect_ward("pothole in Parklands near the mosque").name, "Parklands/Highridge")

    def test_ambiguous_words_need_ward_suffix(self):
        self.assertIsNone(intake.detect_ward("light off near Kenyatta hospital"))
        self.assertEqual(intake.detect_ward("drain blocked in hospital ward").name, "Hospital")
