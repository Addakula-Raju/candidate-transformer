"""Unit tests for the schema validation layer."""

from src.confidence.confidence_engine import ConfidenceEngine
from src.merger.profile_merger import ProfileMerger
from src.models.candidate import RawCandidate, SourceType
from src.validation.schema_validator import SchemaValidator


def _build_valid_profile():
    csv_record = RawCandidate(source=SourceType.RECRUITER_CSV, full_name="Raju Kumar", emails=["a@example.com"])
    pdf_record = RawCandidate(source=SourceType.RESUME_PDF, full_name="Raju Kumar")
    profile, report = ProfileMerger().merge(csv_record, pdf_record)
    ConfidenceEngine().score(profile, report)
    return profile


class TestSchemaValidator:
    def test_valid_canonical_profile_passes(self) -> None:
        profile = _build_valid_profile()
        result = SchemaValidator().validate_canonical(profile.to_canonical_dict())
        assert result.is_valid
        assert result.errors == []

    def test_canonical_missing_required_field_fails(self) -> None:
        instance = {"full_name": "Raju Kumar"}  # missing candidate_id, emails, phones, overall_confidence
        result = SchemaValidator().validate_canonical(instance)
        assert not result.is_valid
        assert len(result.errors) > 0

    def test_canonical_wrong_type_fails(self) -> None:
        profile = _build_valid_profile()
        instance = profile.to_canonical_dict()
        instance["overall_confidence"] = "not-a-number"
        result = SchemaValidator().validate_canonical(instance)
        assert not result.is_valid

    def test_skill_confidence_out_of_range_fails(self) -> None:
        profile = _build_valid_profile()
        instance = profile.to_canonical_dict()
        instance["skills"] = [{"name": "Python", "confidence": 1.5, "sources": ["resume_pdf"]}]
        result = SchemaValidator().validate_canonical(instance)
        assert not result.is_valid

    def test_projection_schema_enforces_required_fields(self) -> None:
        config = {"fields": [{"path": "full_name", "required": True}, {"path": "headline"}]}
        result = SchemaValidator().validate_projection({"headline": "Engineer"}, config)
        assert not result.is_valid
        assert any("full_name" in error for error in result.errors)

    def test_projection_schema_passes_when_required_present(self) -> None:
        config = {"fields": [{"path": "full_name", "required": True}]}
        result = SchemaValidator().validate_projection({"full_name": "Raju Kumar"}, config)
        assert result.is_valid

    def test_build_projection_schema_only_includes_required_fields(self) -> None:
        config = {
            "fields": [
                {"path": "full_name", "required": True},
                {"path": "headline"},
                {"path": "nested.field", "required": True},
            ]
        }
        schema = SchemaValidator.build_projection_schema(config)
        assert set(schema["required"]) == {"full_name", "nested"}
