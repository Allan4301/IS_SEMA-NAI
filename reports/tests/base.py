import shutil
import tempfile

from django.core.management import call_command
from django.test import TestCase, override_settings

TEMP_MEDIA = tempfile.mkdtemp()


@override_settings(
    SMS_BACKEND="console",
    MEDIA_ROOT=TEMP_MEDIA,
    # Tests use the keyword rules only, so results do not depend on a trained model file.
    CLASSIFIER_MODEL_PATH=__import__("pathlib").Path(TEMP_MEDIA) / "no-model.joblib",
    SMS_CALLBACK_TOKEN="",
)
class SeededTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_data", verbosity=0)

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEMP_MEDIA, ignore_errors=True)
