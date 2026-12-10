"""Categorisation of reports (proposal Section 3.5.5).

Two classifiers are available and compared:

* ``KeywordClassifier`` matches the English and Swahili/Sheng keywords stored
  on each Category. It needs no training data and is the baseline.
* ``ModelClassifier`` is a scikit-learn pipeline (character n-gram TF-IDF and
  logistic regression) trained with ``manage.py train_classifier``. Character
  n-grams cope reasonably with misspellings and mixed-language text.

``classify()`` uses the trained model when one exists and falls back to
keywords otherwise. If the result is below
``CLASSIFIER_CONFIDENCE_THRESHOLD`` the report is flagged for manual triage.
"""

import logging
import re
from dataclasses import dataclass
from functools import lru_cache

from django.conf import settings

from .language import tokenize

logger = logging.getLogger(__name__)

MODEL_ONLY_DISCOUNT = 0.8


@dataclass
class ClassificationResult:
    category_slug: str | None
    confidence: float
    method: str

    def is_confident(self, threshold=None):
        threshold = settings.CLASSIFIER_CONFIDENCE_THRESHOLD if threshold is None else threshold
        return self.category_slug is not None and self.confidence >= threshold


class KeywordClassifier:
    """Rule-based classifier over ``{category_slug: [keywords]}``."""

    def __init__(self, keywords):
        self.keywords = {slug: [k.lower() for k in words if k] for slug, words in keywords.items()}

    @classmethod
    def from_database(cls):
        from reports.models import Category

        return cls({c.slug: c.keyword_list() for c in Category.objects.filter(is_active=True)})

    def scores(self, text):
        text = " ".join(tokenize(text))
        padded = f" {text} "
        result = {}
        for slug, words in self.keywords.items():
            score = 0.0
            for word in words:
                if " " in word:
                    # Phrases are matched as a whole and count double.
                    if f" {word} " in padded:
                        score += 2
                elif re.search(rf"\b{re.escape(word)}\w*", text):
                    # Prefix match so that "taka" also matches "takataka" stems
                    # and "pothole" matches "potholes".
                    score += 1
            if score:
                result[slug] = score
        return result

    def classify(self, text):
        scores = self.scores(text)
        if not scores:
            return ClassificationResult(None, 0.0, "keywords")
        ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
        best_slug, best = ranked[0]
        total = sum(scores.values())
        # Share of matched keywords that point to the winning category, scaled
        # down when only a single keyword matched.
        confidence = (best / total) * min(1.0, 0.6 + 0.2 * best)
        return ClassificationResult(best_slug, round(confidence, 3), "keywords")


class ModelClassifier:
    """Wrapper around a trained scikit-learn pipeline saved with joblib."""

    def __init__(self, pipeline):
        self.pipeline = pipeline

    @staticmethod
    def build_pipeline():
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.linear_model import LogisticRegression
        from sklearn.pipeline import Pipeline

        return Pipeline(
            [
                ("tfidf", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), lowercase=True, sublinear_tf=True)),
                ("clf", LogisticRegression(max_iter=2000, alpha=0.2)),
            ]
        )

    @classmethod
    def train(cls, texts, labels):
        pipeline = cls.build_pipeline()
        pipeline.fit(texts, labels)
        return cls(pipeline)

    def save(self, path):
        import joblib

        path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(self.pipeline, path)

    @classmethod
    def load(cls, path):
        import joblib

        return cls(joblib.load(path))

    def classify(self, text):
        probabilities = self.pipeline.predict_proba([text])[0]
        index = probabilities.argmax()
        return ClassificationResult(str(self.pipeline.classes_[index]), round(float(probabilities[index]), 3), "model")


@lru_cache(maxsize=1)
def _load_model(path_str, mtime):
    from pathlib import Path

    return ModelClassifier.load(Path(path_str))


def get_model():
    path = settings.CLASSIFIER_MODEL_PATH
    if not path.exists():
        return None
    try:
        return _load_model(str(path), path.stat().st_mtime)
    except Exception:  # A corrupt or incompatible model must not stop intake.
        logger.exception("Could not load classifier model from %s", path)
        return None


def classify(text):
    """Classify a report description, combining model and keyword results."""
    keyword_result = KeywordClassifier.from_database().classify(text)
    model = get_model()
    if model is None:
        return keyword_result

    model_result = model.classify(text)
    if model_result.category_slug == keyword_result.category_slug and model_result.category_slug:
        # Agreement between the two methods raises confidence.
        confidence = min(1.0, max(model_result.confidence, keyword_result.confidence) + 0.15)
        return ClassificationResult(model_result.category_slug, round(confidence, 3), "model+keywords")
    if keyword_result.confidence > model_result.confidence:
        return keyword_result
    # The model alone, with no keyword support, is discounted: trained on a
    # small labelled set it tends to be overconfident on vague messages.
    discounted = round(model_result.confidence * MODEL_ONLY_DISCOUNT, 3)
    return ClassificationResult(model_result.category_slug, discounted, "model")
