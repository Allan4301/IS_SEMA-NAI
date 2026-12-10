"""Create demo staff accounts and sample reports for trying the system out.

Only for development and demonstrations: refuses to run when DEBUG is off
unless --force is given.
"""

import os
import random
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from reports.models import Department, Report, StaffProfile, Ward
from reports.services import intake

# (ward name, latitude, longitude, landmark) - approximate positions.
PLACES = [
    ("Kayole North", -1.2706, 36.9131, "Kenol stage"),
    ("Nairobi Central", -1.2864, 36.8335, "Muthurwa market"),
    ("Kilimani", -1.2925, 36.7838, "Yaya Centre"),
    ("Kangemi", -1.2668, 36.7455, "Kangemi market"),
    ("Eastleigh North", -1.2731, 36.8512, "First Avenue"),
    ("Mlango Kubwa", -1.2617, 36.8566, "Mlango Kubwa primary"),
    ("Embakasi", -1.3190, 36.8990, "Embakasi village"),
    ("Githurai", -1.2003, 36.9122, "Githurai 45 stage"),
    ("Pipeline", -1.3163, 36.8966, "Pipeline stage"),
    ("Kawangware", -1.2836, 36.7473, "Kawangware 56"),
]

SAMPLES = [
    "Street light at the stage has been off for two weeks and people are being mugged",
    "Taa za barabarani hazijawaka tangu wiki iliyopita ni giza tupu",
    "Garbage has not been collected for three weeks and it smells terrible",
    "Taka hazijazolewa mtaa mzima inanuka vibaya",
    "Huge pothole on the main road damaging matatus",
    "Barabara imeharibika vibaya mashimo kila mahali",
    "The drain is blocked and water floods the road every time it rains",
    "Majitaka yanavuja barabarani karibu na soko",
    "Kuna shida hapa tafadhali mtusaidie",
]

# Set DEMO_PASSWORD in the environment for any deployment others can reach.
DEMO_PASSWORD = os.environ.get("DEMO_PASSWORD") or "sema-demo-2026"


class Command(BaseCommand):
    help = "Create demo staff users and sample reports (development only)."

    def add_arguments(self, parser):
        parser.add_argument("--reports", type=int, default=30)
        parser.add_argument("--force", action="store_true", help="Run even when DEBUG is off.")

    def handle(self, *args, **options):
        if not settings.DEBUG and not options["force"]:
            raise CommandError("Refusing to create demo data with DEBUG off. Use --force if you are sure.")
        if not Ward.objects.exists():
            call_command("seed_data")
        if Report.objects.exists() and not options["force"]:
            self.stdout.write("Reports already exist; skipping demo data.")
            return

        User = get_user_model()
        accounts = [("admin", None, True)] + [(f"{d.slug}-officer", d, False) for d in Department.objects.all()]
        accounts.append(("customer-service", None, False))
        for username, department, superuser in accounts:
            user, created = User.objects.get_or_create(
                username=username,
                defaults={"is_staff": True, "is_superuser": superuser, "first_name": username.replace("-", " ").title()},
            )
            if created:
                user.set_password(DEMO_PASSWORD)
                user.save()
            StaffProfile.objects.update_or_create(user=user, defaults={"department": department})

        rng = random.Random(42)
        statuses = [Report.Status.RECEIVED, Report.Status.ASSIGNED, Report.Status.IN_PROGRESS, Report.Status.RESOLVED]
        made = []
        for i in range(options["reports"]):
            if made and rng.random() < 0.25:
                # A neighbour reporting the same fault a few metres away.
                ward_name, lat, lng, landmark, text = rng.choice(made)
                jitter = 0.0003
            else:
                ward_name, lat, lng, landmark = rng.choice(PLACES)
                lat, lng = lat + rng.uniform(-0.006, 0.006), lng + rng.uniform(-0.006, 0.006)
                text = rng.choice(SAMPLES)
                jitter = 0
                made.append((ward_name, lat, lng, landmark, text))
            report = intake.create_report(
                description=text,
                channel=rng.choice([Report.Channel.WEB, Report.Channel.SMS]),
                ward=Ward.objects.filter(name=ward_name).first(),
                location_text=landmark,
                latitude=lat + rng.uniform(-jitter, jitter),
                longitude=lng + rng.uniform(-jitter, jitter),
                phone=f"07{rng.randint(10000000, 99999999)}",
                notify=False,
            )
            Report.objects.filter(pk=report.pk).update(created_at=timezone.now() - timedelta(days=rng.randint(0, 20)))
            if not report.duplicate_of_id and not report.needs_triage:
                target = rng.choice(statuses)
                if target != Report.Status.RECEIVED:
                    intake.update_status(report, target, note="", notify=False)

        self.stdout.write(self.style.SUCCESS(f"Created {options['reports']} sample reports."))
        shown = DEMO_PASSWORD if not os.environ.get("DEMO_PASSWORD") else "from DEMO_PASSWORD"
        self.stdout.write(f"Staff accounts (password {shown}): " + ", ".join(a[0] for a in accounts))
