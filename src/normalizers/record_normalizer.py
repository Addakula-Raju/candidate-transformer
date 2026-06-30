"""Normalization Layer.

Applies the field-level normalizers (phone, skill, date) to an entire
:class:`RawCandidate`, producing a new, normalized ``RawCandidate``.

This module is intentionally the *only* place that knows how normalizer
functions map onto ``RawCandidate`` fields -- the individual normalizer
modules (``phone_normalizer``, ``skill_normalizer``, ``date_normalizer``)
stay generic and reusable, while this orchestrator wires them together
per the pipeline architecture's "Normalization Layer" stage, which runs
*before* merging so the merge layer only ever deals with already-clean
data (single responsibility: merge layer merges, it does not normalize).
"""

from __future__ import annotations

from src.models.candidate import RawCandidate
from src.normalizers.date_normalizer import normalize_date
from src.normalizers.phone_normalizer import normalize_phones
from src.normalizers.skill_normalizer import normalize_skills


class RecordNormalizer:
    """Normalizes a single :class:`RawCandidate` in place semantics
    (returns a new, normalized copy; never mutates the input).
    """

    def __init__(self, default_phone_region: str = "IN") -> None:
        self._default_phone_region = default_phone_region

    def normalize(self, raw: RawCandidate) -> RawCandidate:
        normalized = raw.model_copy(deep=True)

        normalized.phones = normalize_phones(raw.phones, self._default_phone_region)
        normalized.skills = normalize_skills(raw.skills)

        for entry in normalized.experience:
            entry.start_date = normalize_date(entry.start_date)
            entry.end_date = normalize_date(entry.end_date)

        for entry in normalized.education:
            entry.start_date = normalize_date(entry.start_date)
            entry.end_date = normalize_date(entry.end_date)

        normalized.full_name = self._clean_text(raw.full_name)
        normalized.headline = self._clean_text(raw.headline)
        normalized.emails = [email.strip().lower() for email in raw.emails if email and email.strip()]
        normalized.emails = list(dict.fromkeys(normalized.emails))  # dedupe, preserve order

        return normalized

    @staticmethod
    def _clean_text(value):
        if value is None:
            return None
        cleaned = " ".join(value.split())
        return cleaned or None
