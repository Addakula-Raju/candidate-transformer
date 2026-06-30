from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List

from jsonschema import Draft7Validator

CANONICAL_SCHEMA: Dict[str, Any] = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "title": "CandidateProfile",
    "type": "object",
    "required": ["candidate_id", "full_name", "emails", "phones", "overall_confidence"],
    "properties": {
        "candidate_id": {"type": "string", "minLength": 1},
        "full_name": {"type": "string"},
        "emails": {"type": "array", "items": {"type": "string"}},
        "phones": {"type": "array", "items": {"type": "string"}},
        "location": {
            "type": "object",
            "properties": {
                "city": {"type": ["string", "null"]},
                "region": {"type": ["string", "null"]},
                "country": {"type": ["string", "null"]},
            },
        },
        "links": {
            "type": "object",
            "properties": {
                "linkedin": {"type": ["string", "null"]},
                "github": {"type": ["string", "null"]},
                "portfolio": {"type": ["string", "null"]},
                "other": {"type": "array", "items": {"type": "string"}},
            },
        },
        "headline": {"type": "string"},
        "years_experience": {"type": "number", "minimum": 0},
        "skills": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["name", "confidence", "sources"],
                "properties": {
                    "name": {"type": "string"},
                    "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                    "sources": {"type": "array", "items": {"type": "string"}},
                },
            },
        },
        "experience": {"type": "array"},
        "education": {"type": "array"},
        "provenance": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["field", "source", "method"],
                "properties": {
                    "field": {"type": "string"},
                    "source": {"type": "string"},
                    "method": {"type": "string"},
                },
            },
        },
        "overall_confidence": {"type": "number", "minimum": 0, "maximum": 1},
    },
}


@dataclass
class ValidationResult:
    is_valid: bool
    errors: List[str] = field(default_factory=list)


class SchemaValidator:
    """Validates documents against the canonical and projected schemas."""

    def validate_canonical(self, profile_dict: Dict[str, Any]) -> ValidationResult:
        return self._validate(profile_dict, CANONICAL_SCHEMA)

    def validate_projection(self, output_dict: Dict[str, Any], projection_config: Dict[str, Any]) -> ValidationResult:
        schema = self.build_projection_schema(projection_config)
        return self._validate(output_dict, schema)

    @staticmethod
    def build_projection_schema(projection_config: Dict[str, Any]) -> Dict[str, Any]:
        """Builds a permissive JSON Schema from a projection config.

        Only the *top-level* output keys are validated for presence
        (nested/dotted output paths are checked for their top-level
        segment, since a fully precise nested schema would need to
        mirror the dotted-path semantics of the projection engine
        itself). Fields marked ``required`` in the config become
        ``required`` in the generated schema.
        """

        required_top_level = sorted(
            {
                field_config["path"].split(".")[0]
                for field_config in projection_config.get("fields", [])
                if field_config.get("required", False)
            }
        )
        return {
            "$schema": "http://json-schema.org/draft-07/schema#",
            "title": "ProjectedCandidateOutput",
            "type": "object",
            "required": required_top_level,
        }

    @staticmethod
    def _validate(instance: Dict[str, Any], schema: Dict[str, Any]) -> ValidationResult:
        validator = Draft7Validator(schema)
        errors = sorted(validator.iter_errors(instance), key=lambda e: list(e.path))
        if not errors:
            return ValidationResult(is_valid=True, errors=[])

        formatted = [
            f"{'.'.join(str(p) for p in err.path) or '<root>'}: {err.message}" for err in errors
        ]
        return ValidationResult(is_valid=False, errors=formatted)
