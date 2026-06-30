"""Unit tests for the merge layer and conflict resolution policy."""

from src.merger.conflict_resolver import MergeFieldStatus, resolve_location, resolve_name, resolve_priority_text
from src.merger.profile_merger import ProfileMerger
from src.models.candidate import Location, RawCandidate, SourceType


def _csv(**overrides) -> RawCandidate:
    defaults = dict(source=SourceType.RECRUITER_CSV)
    defaults.update(overrides)
    return RawCandidate(**defaults)


def _pdf(**overrides) -> RawCandidate:
    defaults = dict(source=SourceType.RESUME_PDF)
    defaults.update(overrides)
    return RawCandidate(**defaults)


class TestResolveName:
    def test_longest_name_wins_on_conflict(self) -> None:
        name, status, source = resolve_name("Raju K", "Raju Kumar")
        assert name == "Raju Kumar"
        assert status == MergeFieldStatus.CONFLICT
        assert source == SourceType.RESUME_PDF

    def test_equivalent_names_are_agreement(self) -> None:
        name, status, _ = resolve_name("Raju Kumar", "raju kumar")
        assert status == MergeFieldStatus.AGREEMENT

    def test_single_source_csv_only(self) -> None:
        name, status, source = resolve_name("Raju Kumar", None)
        assert name == "Raju Kumar"
        assert status == MergeFieldStatus.SINGLE_SOURCE
        assert source == SourceType.RECRUITER_CSV

    def test_both_missing(self) -> None:
        name, status, source = resolve_name(None, None)
        assert name == ""
        assert status == MergeFieldStatus.MISSING
        assert source is None


class TestResolvePriorityText:
    def test_resume_wins_on_conflict(self) -> None:
        value, status, source = resolve_priority_text("Recruiter Title", "Resume Headline")
        assert value == "Resume Headline"
        assert status == MergeFieldStatus.CONFLICT
        assert source == SourceType.RESUME_PDF

    def test_csv_only_fallback(self) -> None:
        value, status, source = resolve_priority_text("Recruiter Title", None)
        assert value == "Recruiter Title"
        assert status == MergeFieldStatus.SINGLE_SOURCE
        assert source == SourceType.RECRUITER_CSV


class TestResolveLocation:
    def test_resume_wins_when_both_present_and_differ(self) -> None:
        csv_loc = Location(city="Mumbai", region="Maharashtra", country="India")
        pdf_loc = Location(city="Hyderabad", region="Telangana", country="India")
        location, status, source = resolve_location(csv_loc, pdf_loc)
        assert location.city == "Hyderabad"
        assert status == MergeFieldStatus.CONFLICT
        assert source == SourceType.RESUME_PDF

    def test_csv_only_when_pdf_empty(self) -> None:
        csv_loc = Location(city="Mumbai", region="Maharashtra", country="India")
        location, status, source = resolve_location(csv_loc, Location())
        assert location.city == "Mumbai"
        assert status == MergeFieldStatus.SINGLE_SOURCE
        assert source == SourceType.RECRUITER_CSV


class TestProfileMerger:
    def test_email_union_and_dedup(self) -> None:
        csv_record = _csv(emails=["a@example.com"])
        pdf_record = _pdf(emails=["a@example.com", "b@example.com"])
        profile, _ = ProfileMerger().merge(csv_record, pdf_record)
        assert profile.emails == ["a@example.com", "b@example.com"]

    def test_phone_union_and_dedup(self) -> None:
        csv_record = _csv(phones=["+919876543210"])
        pdf_record = _pdf(phones=["+919876543210", "+918765432109"])
        profile, _ = ProfileMerger().merge(csv_record, pdf_record)
        assert profile.phones == ["+919876543210", "+918765432109"]

    def test_conflicting_names_resolved_deterministically(self) -> None:
        csv_record = _csv(full_name="Raju K")
        pdf_record = _pdf(full_name="Raju Kumar")
        profile, report = ProfileMerger().merge(csv_record, pdf_record)
        assert profile.full_name == "Raju Kumar"
        assert report.field_status["full_name"] == MergeFieldStatus.CONFLICT

    def test_headline_resume_wins(self) -> None:
        csv_record = _csv(headline="Recruiter Title")
        pdf_record = _pdf(headline="Resume Headline")
        profile, _ = ProfileMerger().merge(csv_record, pdf_record)
        assert profile.headline == "Resume Headline"

    def test_location_resume_wins(self) -> None:
        csv_record = _csv(location=Location(city="Mumbai"))
        pdf_record = _pdf(location=Location(city="Hyderabad"))
        profile, _ = ProfileMerger().merge(csv_record, pdf_record)
        assert profile.location.city == "Hyderabad"

    def test_skill_union_and_dedup_with_sources(self) -> None:
        csv_record = _csv(skills=["Python", "SQL"])
        pdf_record = _pdf(skills=["Python", "Docker"])
        profile, report = ProfileMerger().merge(csv_record, pdf_record)
        skill_names = [s.name for s in profile.skills]
        assert skill_names == ["Python", "SQL", "Docker"]
        python_skill = next(s for s in profile.skills if s.name == "Python")
        assert set(python_skill.sources) == {SourceType.RECRUITER_CSV, SourceType.RESUME_PDF}

    def test_merge_is_deterministic_across_repeated_runs(self) -> None:
        csv_record = _csv(full_name="Raju Kumar", emails=["a@example.com"])
        pdf_record = _pdf(full_name="Raju Kumar", emails=["a@example.com"])
        profile_1, _ = ProfileMerger().merge(csv_record, pdf_record)
        profile_2, _ = ProfileMerger().merge(csv_record, pdf_record)
        assert profile_1.candidate_id == profile_2.candidate_id
        assert profile_1.model_dump() == profile_2.model_dump()

    def test_completely_empty_sources_does_not_crash(self) -> None:
        profile, report = ProfileMerger().merge(_csv(), _pdf())
        assert profile.full_name == ""
        assert profile.emails == []
        assert report.field_status["full_name"] == MergeFieldStatus.MISSING
