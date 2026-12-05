"""OPTIONAL online fact-check hook. DISABLED by default and never enabled by this project.

FakeMediaChecker is fully offline. If you ever want to query an online fact-check / reverse-image
service, implement ``lookup`` below and set ``ENABLED = True`` yourself.

Privacy rules for any implementation:
  * send only the perceptual hash (a 64-bit fingerprint), never the image itself;
  * get the user's explicit consent first, because even a hash can identify a known image;
  * do not log or store responses with personal data.
"""
from __future__ import annotations

ENABLED = False  # <-- leave False unless you deliberately wire up a service


def lookup(phash_value: int):  # pragma: no cover - intentionally a stub
    """Return fact-check info for a perceptual hash, or None. Implement here."""
    raise NotImplementedError("Online lookup is not implemented; this project is offline-only.")


def maybe_lookup(phash_value: int):
    if not ENABLED:
        return None
    return lookup(phash_value)
