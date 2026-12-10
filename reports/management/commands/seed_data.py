from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils.text import slugify

from reports.data.seed import CATEGORIES, DEPARTMENTS, WARDS
from reports.models import Category, Department, Ward


class Command(BaseCommand):
    help = "Load Nairobi's wards and the starting departments and categories. Safe to run more than once."

    @transaction.atomic
    def handle(self, *args, **options):
        for dept in DEPARTMENTS:
            Department.objects.update_or_create(
                slug=dept["slug"], defaults={"name": dept["name"], "description": dept["description"]}
            )
        for cat in CATEGORIES:
            Category.objects.update_or_create(
                slug=cat["slug"],
                defaults={
                    "name": cat["name"],
                    "name_sw": cat["name_sw"],
                    "department": Department.objects.get(slug=cat["department"]),
                    "keywords_en": cat["keywords_en"],
                    "keywords_sw": cat["keywords_sw"],
                },
            )
        count = 0
        for sub_county, wards in WARDS.items():
            for name in wards:
                Ward.objects.update_or_create(
                    slug=slugify(name.replace("/", " ")), defaults={"name": name, "sub_county": sub_county}
                )
                count += 1
        self.stdout.write(
            self.style.SUCCESS(f"Loaded {len(DEPARTMENTS)} departments, {len(CATEGORIES)} categories, {count} wards.")
        )
