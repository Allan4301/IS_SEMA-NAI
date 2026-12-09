"""Compile locale/*/LC_MESSAGES/django.po to .mo without GNU gettext.

On a machine with gettext installed, `python manage.py compilemessages` does
the same. To add new strings there, run `python manage.py makemessages -l sw`.
"""

from pathlib import Path

import polib

root = Path(__file__).resolve().parent.parent / "locale"
for po_path in root.glob("*/LC_MESSAGES/django.po"):
    po = polib.pofile(str(po_path))
    po.save_as_mofile(str(po_path.with_suffix(".mo")))
    print(f"Compiled {po_path.relative_to(root.parent)} ({po.percent_translated()}% translated)")
