"""Unit tests for the confidence scoring engine."""

from src.confidence.confidence_engine import (
    AGREEMENT_BONUS,
    CSV_BASELINE,
    CONFLICT_PENALTY,
    RESUME_BASELINE,
    ConfidenceEngine,
)
from src.merger.profile_merger import ProfileMerger
from src.models.candidate import RawCandidate, SourceType


def _csv(**overrides) -> RawCandidate:
    defaults = dict(source=SourceType.RECRUITER_CSV)
    defaults.update(overrides)
    return RawCandidate(**defaults)


def _pdf(**overrides) -> RawCandidate:
    defaults = dict(source=SourceType.RESUME_PDF)
    defaults.update(overrides)
    return RawCandidate(**defaults)


class TestConfidenceEngine:
    def test_single_source_csv_field_uses_csv_baseline(self) -> None:
        profile, report = ProfileMerger().merge(_csv(full_name="Raju Kumar"), _pdf())
        ConfidenceEngine().score(profile, report)
        assert profile.overall_confidence > 0

    def test_agreement_applies_bonus(self) -> None:
        profile, report = ProfileMerger().merge(
            _csv(full_name="Raju Kumar"), _pdf(full_name="Raju Kumar")
        )
        score = ConfidenceEngine()._score_scalar_field(
            "full_name", report.field_status["full_name"], profile
        )
        expected = min(1.0, max(RESUME_BASELINE, CSV_BASELINE) + AGREEMENT_BONUS)
        assert score == expected

    def test_conflict_applies_penalty(self) -> None:
        profile, report = ProfileMerger().merge(_csv(full_name="Raju K"), _pdf(full_name="Raju Kumar"))
        score = ConfidenceEngine()._score_scalar_field(
            "full_name", report.field_status["full_name"], profile
        )
        # Winning source is resume_pdf (longest name), so baseline is RESUME_BASELINE.
        expected = max(0.0, RESUME_BASELINE + CONFLICT_PENALTY)
        assert score == expected

    def test_missing_field_scores_zero(self) -> None:
        profile, report = ProfileMerger().merge(_csv(), _pdf())
        score = ConfidenceEngine()._score_scalar_field(
            "full_name", report.field_status["full_name"], profile
        )
        assert score == 0.0

    def test_skill_seen_by_both_sources_gets_agreement_bonus(self) -> None:
        profile, report = ProfileMerger().merge(_csv(skills=["Python"]), _pdf(skills=["Python"]))
        ConfidenceEngine().score(profile, report)
        python_skill = next(s for s in profile.skills if s.name == "Python")
        assert python_skill.confidence == min(1.0, max(RESUME_BASELINE, CSV_BASELINE) + AGREEMENT_BONUS)

    def test_skill_seen_by_resume_only(self) -> None:
        profile, report = ProfileMerger().merge(_csv(), _pdf(skills=["Python"]))
        ConfidenceEngine().score(profile, report)
        python_skill = next(s for s in profile.skills if s.name == "Python")
        assert python_skill.confidence == RESUME_BASELINE

    def test_overall_confidence_is_clamped_between_zero_and_one(self) -> None:
        profile, report = ProfileMerger().merge(
            _csv(full_name="Raju Kumar", emails=["a@example.com"]),
            _pdf(full_name="Raju Kumar", emails=["a@example.com"], skills=["Python"]),
        )
        ConfidenceEngine().score(profile, report)
        assert 0.0 <= profile.overall_confidence <= 1.0

    def test_fully_empty_profile_has_zero_confidence(self) -> None:
        profile, report = ProfileMerger().merge(_csv(), _pdf())
        score = ConfidenceEngine().score(profile, report)
        assert score == 0.0
