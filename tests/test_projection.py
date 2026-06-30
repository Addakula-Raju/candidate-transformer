"""Unit tests for the runtime projection engine."""

import pytest

from src.confidence.confidence_engine import ConfidenceEngine
from src.merger.profile_merger import ProfileMerger
from src.models.candidate import Location, RawCandidate, SourceType
from src.projection.projection_engine import ProjectionEngine, ProjectionError


def _build_profile():
    csv_record = RawCandidate(
        source=SourceType.RECRUITER_CSV,
        full_name="Raju Kumar",
        emails=["recruiter@example.com"],
        phones=["+919876543210"],
    )
    pdf_record = RawCandidate(
        source=SourceType.RESUME_PDF,
        full_name="Raju Kumar",
        emails=["resume@example.com"],
        skills=["Python", "Java"],
        headline="AI/ML Engineer",
        location=Location(city="Hyderabad", region="Telangana", country="India"),
    )
    profile, report = ProfileMerger().merge(csv_record, pdf_record)
    ConfidenceEngine().score(profile, report)
    return profile


class TestProjectionEngine:
    def test_field_selection_only_includes_listed_fields(self) -> None:
        profile = _build_profile()
        config = {"fields": [{"path": "full_name"}]}
        output = ProjectionEngine().project(profile, config)
        assert output == {"full_name": "Raju Kumar"}

    def test_field_renaming(self) -> None:
        profile = _build_profile()
        config = {"fields": [{"path": "candidate_name", "from": "full_name"}]}
        output = ProjectionEngine().project(profile, config)
        assert output == {"candidate_name": "Raju Kumar"}

    def test_path_remapping_with_list_index(self) -> None:
        profile = _build_profile()
        config = {"fields": [{"path": "primary_email", "from": "emails[0]"}]}
        output = ProjectionEngine().project(profile, config)
        assert output["primary_email"] == "recruiter@example.com"

    def test_path_remapping_with_map_syntax(self) -> None:
        profile = _build_profile()
        config = {"fields": [{"path": "skill_names", "from": "skills[].name"}]}
        output = ProjectionEngine().project(profile, config)
        assert output["skill_names"] == ["Python", "Java"]

    def test_nested_output_path_creates_intermediate_dicts(self) -> None:
        profile = _build_profile()
        config = {"fields": [{"path": "contact.email", "from": "emails[0]"}]}
        output = ProjectionEngine().project(profile, config)
        assert output["contact"]["email"] == "recruiter@example.com"

    def test_confidence_toggle_on(self) -> None:
        profile = _build_profile()
        config = {"fields": [{"path": "full_name"}], "include_confidence": True}
        output = ProjectionEngine().project(profile, config)
        assert "overall_confidence" in output

    def test_confidence_toggle_off(self) -> None:
        profile = _build_profile()
        config = {"fields": [{"path": "full_name"}], "include_confidence": False}
        output = ProjectionEngine().project(profile, config)
        assert "overall_confidence" not in output

    def test_missing_strategy_null(self) -> None:
        profile = _build_profile()
        config = {"fields": [{"path": "ghost", "from": "nonexistent"}], "on_missing": "null"}
        output = ProjectionEngine().project(profile, config)
        assert output == {"ghost": None}

    def test_missing_strategy_omit(self) -> None:
        profile = _build_profile()
        config = {"fields": [{"path": "ghost", "from": "nonexistent"}], "on_missing": "omit"}
        output = ProjectionEngine().project(profile, config)
        assert output == {}

    def test_missing_strategy_error(self) -> None:
        profile = _build_profile()
        config = {"fields": [{"path": "ghost", "from": "nonexistent"}], "on_missing": "error"}
        with pytest.raises(ProjectionError):
            ProjectionEngine().project(profile, config)

    def test_required_field_overrides_global_null_strategy(self) -> None:
        profile = _build_profile()
        config = {
            "fields": [{"path": "ghost", "from": "nonexistent", "required": True}],
            "on_missing": "null",
        }
        with pytest.raises(ProjectionError):
            ProjectionEngine().project(profile, config)

    def test_phone_normalize_e164(self) -> None:
        profile = _build_profile()
        config = {"fields": [{"path": "phone", "from": "phones[0]", "normalize": "E164"}]}
        output = ProjectionEngine().project(profile, config)
        assert output["phone"] == "+919876543210"

    def test_skill_normalize_canonical(self) -> None:
        profile = _build_profile()
        config = {"fields": [{"path": "skills", "from": "skills[].name", "normalize": "canonical"}]}
        output = ProjectionEngine().project(profile, config)
        assert output["skills"] == ["Python", "Java"]

    def test_invalid_normalize_strategy_raises(self) -> None:
        profile = _build_profile()
        config = {"fields": [{"path": "phone", "from": "phones[0]", "normalize": "bogus"}]}
        with pytest.raises(ProjectionError):
            ProjectionEngine().project(profile, config)

    def test_invalid_on_missing_strategy_raises(self) -> None:
        profile = _build_profile()
        config = {"fields": [{"path": "full_name"}], "on_missing": "bogus"}
        with pytest.raises(ProjectionError):
            ProjectionEngine().project(profile, config)

    def test_malformed_config_missing_fields_key_raises(self) -> None:
        profile = _build_profile()
        with pytest.raises(ProjectionError):
            ProjectionEngine().project(profile, {})

    def test_malformed_config_empty_fields_list_raises(self) -> None:
        profile = _build_profile()
        with pytest.raises(ProjectionError):
            ProjectionEngine().project(profile, {"fields": []})

    def test_malformed_field_config_not_a_dict_raises(self) -> None:
        profile = _build_profile()
        with pytest.raises(ProjectionError):
            ProjectionEngine().project(profile, {"fields": ["full_name"]})

    def test_field_config_missing_path_key_raises(self) -> None:
        profile = _build_profile()
        with pytest.raises(ProjectionError):
            ProjectionEngine().project(profile, {"fields": [{"from": "full_name"}]})
