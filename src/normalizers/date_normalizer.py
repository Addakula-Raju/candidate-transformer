"""Date normalization.

Normalizes free-text dates (as commonly found on resumes, e.g.
``"Jan 2020"``, ``"2020-01-15"``, ``"March 2021"``) to the canonical
``YYYY-MM`` form. The special token ``"present"`` (case-insensitive,
also matching "current"/"ongoing") is preserved as the literal string
``"present"`` rather than being parsed as a date, since it represents an
open-ended range, not a calendar month.
"""

from __future__ import annotations

import logging
import re
from typing import Optional

from dateutil import parser as dateutil_parser

logger = logging.getLogger("candidate_transformer.normalizers.date")

_PRESENT_PATTERN = re.compile(r"^(present|current|currently|ongoing|now)$", re.IGNORECASE)


def normalize_date(raw_date: Optional[str]) -> Optional[str]:
    """Normalize a single free-text date string to ``YYYY-MM``.

    Returns ``"present"`` for open-ended date markers, and ``None`` (with
    a logged warning) if the string cannot be parsed at all.
    """

    if not raw_date or not raw_date.strip():
        return None

    cleaned = raw_date.strip()

    if _PRESENT_PATTERN.match(cleaned):
        return "present"

    try:
        # default=... anchors missing components (e.g. a bare year) to a
        # known reference date so we get deterministic output instead of
        # silently depending on "today" at parse time for the day field.
        parsed = dateutil_parser.parse(cleaned, default=_reference_date(), fuzzy=True)
    except (ValueError, OverflowError) as exc:
        logger.warning("Could not parse date '%s': %s", cleaned, exc)
        return None

    return f"{parsed.year:04d}-{parsed.month:02d}"


def _reference_date():
    from datetime import datetime

    return datetime(1, 1, 1)
