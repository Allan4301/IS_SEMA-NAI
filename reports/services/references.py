"""Reference numbers given to residents, e.g. SN-4F7K9Q.

Six characters from an alphabet without look-alike characters (0/O, 1/I/L),
so a reference is easy to read back and type on a feature phone.
"""

import re
import secrets

ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
PREFIX = "SN-"
REFERENCE_RE = re.compile(r"\bSN[\s\-]?([2-9A-HJKMNP-Z]{6})\b", re.IGNORECASE)


def generate_reference(exists=None, length=6):
    """Generate a reference not already in use.

    ``exists`` is a callable that returns True if a reference is taken.
    """
    while True:
        ref = PREFIX + "".join(secrets.choice(ALPHABET) for _ in range(length))
        if exists is None or not exists(ref):
            return ref


def normalise_reference(text):
    """Find a reference in free text and return it in canonical form, or None.

    Accepts "sn-4f7k9q", "SN 4F7K9Q", "SN4F7K9Q".
    """
    match = REFERENCE_RE.search((text or "").upper())
    return f"{PREFIX}{match.group(1).upper()}" if match else None
