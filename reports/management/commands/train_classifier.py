"""Train the scikit-learn report classifier and compare it with keyword rules.

Training data is the labelled CSV in reports/data/ plus, with
--include-reports, reports whose category was confirmed by staff.
"""

import csv
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from reports.models import Report
from reports.services.classifier import KeywordClassifier, ModelClassifier

DEFAULT_CSV = Path(settings.BASE_DIR) / "reports" / "data" / "training_reports.csv"


class Command(BaseCommand):
    help = "Train the report classifier, print a comparison with the keyword rules, and save the model."

    def add_arguments(self, parser):
        parser.add_argument("--csv", default=str(DEFAULT_CSV), help="CSV file with text,category columns.")
        parser.add_argument(
            "--include-reports", action="store_true", help="Also train on reports whose category staff confirmed."
        )
        parser.add_argument("--no-save", action="store_true", help="Evaluate only; do not write the model file.")

    def handle(self, *args, **options):
        texts, labels = [], []
        with open(options["csv"], newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                texts.append(row["text"])
                labels.append(row["category"])
        if options["include_reports"]:
            for report in Report.objects.filter(classification_method="staff", category__isnull=False):
                texts.append(report.description)
                labels.append(report.category.slug)

        self.stdout.write(f"{len(texts)} labelled examples across {len(set(labels))} categories.")
        self._compare(texts, labels)

        model = ModelClassifier.train(texts, labels)
        if not options["no_save"]:
            model.save(settings.CLASSIFIER_MODEL_PATH)
            self.stdout.write(self.style.SUCCESS(f"Model saved to {settings.CLASSIFIER_MODEL_PATH}"))

    def _compare(self, texts, labels):
        from sklearn.model_selection import StratifiedKFold, cross_val_predict

        smallest = min(labels.count(label) for label in set(labels))
        folds = min(5, smallest)
        if folds < 2:
            self.stdout.write("Not enough examples per category for cross-validation; skipping comparison.")
            return

        pipeline = ModelClassifier.build_pipeline()
        predicted = cross_val_predict(
            pipeline, texts, labels, cv=StratifiedKFold(n_splits=folds, shuffle=True, random_state=1)
        )
        model_acc = sum(p == y for p, y in zip(predicted, labels)) / len(labels)

        keywords = KeywordClassifier.from_database()
        kw_predicted = [keywords.classify(t).category_slug for t in texts]
        kw_acc = sum(p == y for p, y in zip(kw_predicted, labels)) / len(labels)
        unclassified = sum(p is None for p in kw_predicted)

        self.stdout.write(f"Keyword rules accuracy: {kw_acc:.1%} ({unclassified} with no keyword match)")
        self.stdout.write(f"Trained model accuracy ({folds}-fold cross-validation): {model_acc:.1%}")
