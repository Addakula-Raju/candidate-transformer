"""Provenance tracking.

A thin, intentionally dumb recorder: it does not decide *what* should be
tracked (that decision lives in the merge layer, which knows where each
field's final value came from) -- it only provides a single, consistent
way to append a well-formed :class:`ProvenanceEntry` so every call site
produces an identically-shaped record.

Keeping this as its own module (rather than inlining ``.append(...)``
calls inside the merger) makes provenance a first-class, independently
testable concern, and is the natural place to extend behaviour later
(e.g. emitting provenance to a structured log sink in production).
"""

from __future__ import annotations

from typing import Optional

from src.models.candidate import CandidateProfile, ExtractionMethod, ProvenanceEntry, SourceType
from src.utils.helpers import truncate


class ProvenanceTracker:
    """Records provenance entries onto a :class:`CandidateProfile`."""

    def __init__(self, profile: CandidateProfile) -> None:
        self._profile = profile

    def record(
        self,
        field: str,
        source: SourceType,
        method: ExtractionMethod,
        value: Optional[object] = None,
    ) -> None:
        """Append a provenance entry for ``field``.

        ``value`` is only used to produce a short, human-readable
        ``value_summary`` -- it is never stored verbatim if it is long,
        to keep the provenance log compact.
        """

        summary = truncate(str(value)) if value is not None else None
        self._profile.provenance.append(
            ProvenanceEntry(field=field, source=source, method=method, value_summary=summary)
        )
