"""Confidence Engine.

Implements the assignment's confidence scoring rules:

    * Resume PDF extraction baseline confidence = 0.90
    * Recruiter CSV baseline confidence        = 0.80
    * Cross-source agreement on a field        = +0.10
    * Cross-source conflict on a field         = -0.15
    * Missing field                            = 0.0

Field-level confidence
-----------------------
For a scalar field (name, headline, location, ...), the baseline is the
weight of whichever source actually *won* (per the merge report's
``field_status``):

    * ``SINGLE_SOURCE`` -> the contributing source's baseline weight.
    * ``AGREEMENT``     -> the *highest* baseline of the two sources,
                            plus the +0.10 agreement bonus.
    * ``CONFLICT``      -> the winning source's baseline, minus the
                            -0.15 conflict penalty (a conflict is still
                            evidence the data is messier, even though
                            the merge policy deterministically picked a
                            winner).
    * ``MISSING``       -> 0.0.

All scores are clamped to ``[0.0, 1.0]``.

Skill-level confidence
------------------------
Skills are presence-based (a skill is either listed by a source or it
is not), so there is no "conflicting value" for an individual skill --
only "seen by one source" vs. "seen by both". A skill seen by both
sources is the union-level analogue of agreement and receives the same
+0.10 bonus on top of the highest contributing source's baseline.

Overall confidence
--------------------
``overall_confidence`` is a weighted average across the profile's
fields. Field weights reflect how central a field is to a *candidate
identity* record (name/contact info weighted highest; nice-to-have
narrative fields like headline/location weighted lower). The weighting
scheme is intentionally explicit and documented here rather than
buried in a magic-number dict, so a reviewer can audit it directly.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict

from src.merger.conflict_resolver import MergeFieldStatus
from src.merger.profile_merger import MergeReport
from src.models.candidate import CandidateProfile, SourceType

RESUME_BASELINE = 0.90
CSV_BASELINE = 0.80
AGREEMENT_BONUS = 0.10
CONFLICT_PENALTY = -0.15
MISSING_SCORE = 0.0

# Relative importance of each field when computing overall_confidence.
# Identity-critical fields (name/contact) dominate; descriptive fields
# (headline/location) and history fields contribute less.
FIELD_WEIGHTS: Dict[str, float] = {
    "full_name": 1.0,
    "emails": 1.0,
    "phones": 0.8,
    "headline": 0.6,
    "location": 0.5,
    "skills": 1.0,
    "experience": 0.7,
    "education": 0.5,
    "years_experience": 0.4,
}


@dataclass
class FieldConfidence:
    field: str
    score: float
    status: MergeFieldStatus


class ConfidenceEngine:
    """Computes per-field and overall confidence for a merged profile."""

    def score(self, profile: CandidateProfile, report: MergeReport) -> float:
        field_scores: Dict[str, float] = {}

        for field_name, status in report.field_status.items():
            if field_name in FIELD_WEIGHTS:
                field_scores[field_name] = self._score_scalar_field(field_name, status, profile)

        if "skills" not in field_scores:
            field_scores["skills"] = self._score_skills(profile, report)
        else:
            # Skills participate via per-skill scoring even if a generic
            # field_status entry happened to exist; per-skill scoring is
            # authoritative for the "skills" weight.
            field_scores["skills"] = self._score_skills(profile, report)

        overall = self._weighted_average(field_scores)
        profile.overall_confidence = round(overall, 4)
        return profile.overall_confidence

    # -- scalar fields -----------------------------------------------------

    @staticmethod
    def _score_scalar_field(field_name: str, status: MergeFieldStatus, profile: CandidateProfile) -> float:
        if status == MergeFieldStatus.MISSING:
            return MISSING_SCORE

        winning_source = ConfidenceEngine._infer_winning_source(field_name, profile)
        baseline = RESUME_BASELINE if winning_source == SourceType.RESUME_PDF else CSV_BASELINE

        if status == MergeFieldStatus.AGREEMENT:
            score = max(RESUME_BASELINE, CSV_BASELINE) + AGREEMENT_BONUS
        elif status == MergeFieldStatus.CONFLICT:
            score = baseline + CONFLICT_PENALTY
        else:  # SINGLE_SOURCE
            score = baseline

        return ConfidenceEngine._clamp(score)

    @staticmethod
    def _infer_winning_source(field_name: str, profile: CandidateProfile) -> SourceType:
        """Best-effort lookup of which source's provenance entries are
        most recent for ``field_name`` -- used only to pick the correct
        baseline weight when scoring SINGLE_SOURCE / CONFLICT fields.
        """

        matching = [entry for entry in profile.provenance if entry.field == field_name]
        if matching:
            return matching[-1].source
        return SourceType.RECRUITER_CSV

    # -- skills --------------------------------------------------------------

    @staticmethod
    def _score_skills(profile: CandidateProfile, report: MergeReport) -> float:
        if not profile.skills:
            return MISSING_SCORE

        for skill in profile.skills:
            sources = set(skill.sources)
            if SourceType.RESUME_PDF in sources and SourceType.RECRUITER_CSV in sources:
                score = max(RESUME_BASELINE, CSV_BASELINE) + AGREEMENT_BONUS
            elif SourceType.RESUME_PDF in sources:
                score = RESUME_BASELINE
            elif SourceType.RECRUITER_CSV in sources:
                score = CSV_BASELINE
            else:
                score = MISSING_SCORE
            skill.confidence = ConfidenceEngine._clamp(score)

        return sum(skill.confidence for skill in profile.skills) / len(profile.skills)

    # -- aggregation -----------------------------------------------------------

    @staticmethod
    def _weighted_average(field_scores: Dict[str, float]) -> float:
        total_weight = 0.0
        weighted_sum = 0.0
        for field_name, score in field_scores.items():
            weight = FIELD_WEIGHTS.get(field_name, 0.0)
            weighted_sum += score * weight
            total_weight += weight
        if total_weight == 0:
            return 0.0
        return weighted_sum / total_weight

    @staticmethod
    def _clamp(value: float) -> float:
        return max(0.0, min(1.0, value))
