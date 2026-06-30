"""Phone number normalization.

All phone numbers are normalized to E.164 (e.g. ``+919876543210``) using
the ``phonenumbers`` library (Google's libphonenumber port), which is the
industry-standard tool for this -- hand-rolled regex normalization is a
well-known source of subtle bugs (country-code ambiguity, variable-length
national numbers, etc.).

Design decision: default region.
---------------------------------
A bare national number like ``9876543210`` is ambiguous without a region
hint. The assignment's examples are Indian numbers, and recruiter data in
this pipeline's target use case is overwhelmingly domestic, so we default
the parsing region to ``IN`` when no ``+<country code>`` prefix is present.
This is documented as an explicit assumption in the design doc and is
configurable via the ``default_region`` parameter rather than hardcoded
deep in the call stack.
"""

from __future__ import annotations

import logging
from typing import List, Optional

import phonenumbers
from phonenumbers import NumberParseException

logger = logging.getLogger("candidate_transformer.normalizers.phone")

DEFAULT_REGION = "IN"


def normalize_phone(raw_phone: Optional[str], default_region: str = DEFAULT_REGION) -> Optional[str]:
    """Normalize a single raw phone string to E.164.

    Returns ``None`` (and logs a warning) if the input is empty or cannot
    be parsed into a valid number -- this function never raises, in
    keeping with the pipeline's robustness requirements.
    """

    if not raw_phone or not raw_phone.strip():
        return None

    cleaned = raw_phone.strip()

    try:
        parsed = phonenumbers.parse(cleaned, default_region)
    except NumberParseException as exc:
        logger.warning("Could not parse phone number '%s': %s", cleaned, exc)
        return None

    if not phonenumbers.is_valid_number(parsed):
        logger.warning("Phone number '%s' parsed but is not valid.", cleaned)
        return None

    return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)


def normalize_phones(
    raw_phones: List[str], default_region: str = DEFAULT_REGION
) -> List[str]:
    """Normalize and deduplicate a list of raw phone strings.

    Invalid numbers are dropped (with a warning already logged by
    :func:`normalize_phone`) rather than aborting the whole batch.
    Order of first appearance is preserved for deterministic output.
    """

    seen: set = set()
    result: List[str] = []
    for raw in raw_phones:
        normalized = normalize_phone(raw, default_region)
        if normalized and normalized not in seen:
            seen.add(normalized)
            result.append(normalized)
    return result
