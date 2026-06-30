"""Conflict Resolution Layer.

Pure, deterministic functions that decide a single winning value when
two normalized sources disagree on a scalar field (name, headline,
location). Kept separate from :mod:`profile_merger` so the *policy*
("longest name wins", "resume wins for headline/location") is isolated,
independently testable, and easy to audit against the assignment's
written merge policy -- the merger module is only responsible for
orchestration (calling these functions and assembling the result), not
for embedding the decision logic inline.

Every resolver function returns a tuple of
``(winning_value, status, winning_source)`` where ``status`` is one of
the :class:`MergeFieldStatus` values, so the confidence engine can later
apply the assignment's agreement/conflict adjustments without having to
re-derive whether a conflict occurred.
"""

from __future__ import annotations

from enum import Enum
from typing import Optional, Tuple

from src.models.candidate import Location, SourceType


class MergeFieldStatus(str, Enum):
    """Describes how a single field's final value was determined."""

    AGREEMENT = "agreement"  # both sources present and equivalent
    CONFLICT = "conflict"  # both sources present and different
    SINGLE_SOURCE = "single_source"  # only one source had a value
    MISSING = "missing"  # neither source had a value


def resolve_name(
    csv_name: Optional[str], pdf_name: Optional[str]
) -> Tuple[str, MergeFieldStatus, Optional[SourceType]]:
    """Merge policy: "choose the longest valid name"."""

    if csv_name and pdf_name:
        if csv_name.strip().lower() == pdf_name.strip().lower():
            longest = pdf_name if len(pdf_name) >= len(csv_name) else csv_name
            return longest, MergeFieldStatus.AGREEMENT, SourceType.RESUME_PDF
        winner = pdf_name if len(pdf_name) >= len(csv_name) else csv_name
        source = SourceType.RESUME_PDF if winner is pdf_name else SourceType.RECRUITER_CSV
        return winner, MergeFieldStatus.CONFLICT, source

    if pdf_name:
        return pdf_name, MergeFieldStatus.SINGLE_SOURCE, SourceType.RESUME_PDF
    if csv_name:
        return csv_name, MergeFieldStatus.SINGLE_SOURCE, SourceType.RECRUITER_CSV
    return "", MergeFieldStatus.MISSING, None


def resolve_priority_text(
    csv_value: Optional[str], pdf_value: Optional[str]
) -> Tuple[str, MergeFieldStatus, Optional[SourceType]]:
    """Generic "resume wins" policy for scalar text fields (headline).

    Still reports ``CONFLICT`` (not just silently overwriting) when both
    sources disagree, since the assignment requires conflicts to be
    visible to the confidence engine even when a priority rule breaks
    the tie deterministically.
    """

    if csv_value and pdf_value:
        status = (
            MergeFieldStatus.AGREEMENT
            if csv_value.strip().lower() == pdf_value.strip().lower()
            else MergeFieldStatus.CONFLICT
        )
        return pdf_value, status, SourceType.RESUME_PDF

    if pdf_value:
        return pdf_value, MergeFieldStatus.SINGLE_SOURCE, SourceType.RESUME_PDF
    if csv_value:
        return csv_value, MergeFieldStatus.SINGLE_SOURCE, SourceType.RECRUITER_CSV
    return "", MergeFieldStatus.MISSING, None


def resolve_location(
    csv_location: Location, pdf_location: Location
) -> Tuple[Location, MergeFieldStatus, Optional[SourceType]]:
    """Merge policy: "resume wins" for location."""

    csv_empty, pdf_empty = csv_location.is_empty(), pdf_location.is_empty()

    if not csv_empty and not pdf_empty:
        status = (
            MergeFieldStatus.AGREEMENT
            if csv_location.model_dump() == pdf_location.model_dump()
            else MergeFieldStatus.CONFLICT
        )
        return pdf_location, status, SourceType.RESUME_PDF

    if not pdf_empty:
        return pdf_location, MergeFieldStatus.SINGLE_SOURCE, SourceType.RESUME_PDF
    if not csv_empty:
        return csv_location, MergeFieldStatus.SINGLE_SOURCE, SourceType.RECRUITER_CSV
    return Location(), MergeFieldStatus.MISSING, None
