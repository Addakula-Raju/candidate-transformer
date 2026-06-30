
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from src.models.candidate import CandidateProfile
from src.normalizers.phone_normalizer import normalize_phone
from src.normalizers.skill_normalizer import normalize_skill
from src.utils.helpers import get_by_path

logger = logging.getLogger("candidate_transformer.projection")

_VALID_MISSING_STRATEGIES = {"null", "omit", "error"}
_VALID_NORMALIZERS = {"E164", "canonical"}


class ProjectionError(Exception):
    """Raised for malformed projection configs or required-field failures."""


class ProjectionEngine:
    """Projects a canonical profile through a runtime configuration."""

    def project(self, profile: CandidateProfile, config: Dict[str, Any]) -> Dict[str, Any]:
        self._validate_config_shape(config)

        canonical = profile.to_canonical_dict()
        on_missing_default = config.get("on_missing", "null")
        if on_missing_default not in _VALID_MISSING_STRATEGIES:
            raise ProjectionError(
                f"Invalid on_missing strategy '{on_missing_default}'. "
                f"Must be one of {sorted(_VALID_MISSING_STRATEGIES)}."
            )

        output: Dict[str, Any] = {}

        for field_config in config["fields"]:
            self._project_field(canonical, field_config, on_missing_default, output)

        if config.get("include_confidence", False):
            output["overall_confidence"] = profile.overall_confidence

        return output

    # -- per-field projection ------------------------------------------------

    def _project_field(
        self,
        canonical: Dict[str, Any],
        field_config: Dict[str, Any],
        on_missing_default: str,
        output: Dict[str, Any],
    ) -> None:
        if "path" not in field_config:
            raise ProjectionError(f"Projection field config missing required 'path' key: {field_config}")

        output_path = field_config["path"]
        source_path = field_config.get("from", output_path)
        required = bool(field_config.get("required", False))
        normalize = field_config.get("normalize")

        if normalize is not None and normalize not in _VALID_NORMALIZERS:
            raise ProjectionError(
                f"Invalid normalize strategy '{normalize}' for field '{output_path}'. "
                f"Must be one of {sorted(_VALID_NORMALIZERS)}."
            )

        try:
            value = get_by_path(canonical, source_path)
        except Exception as exc:  # noqa: BLE001 - malformed path is a data problem, not a crash
            logger.warning("Invalid projection path '%s' for field '%s': %s", source_path, output_path, exc)
            value = None

        value = self._apply_normalizer(value, normalize)
        is_missing = value is None or value == [] or value == ""

        if is_missing:
            self._handle_missing(output_path, source_path, required, on_missing_default, output)
            return

        self._set_by_path(output, output_path, value)

    @staticmethod
    def _apply_normalizer(value: Any, normalize: Optional[str]) -> Any:
        if normalize is None or value is None:
            return value
        if normalize == "E164":
            if isinstance(value, list):
                return [normalize_phone(v) for v in value if v]
            return normalize_phone(value)
        if normalize == "canonical":
            if isinstance(value, list):
                return [normalize_skill(v) for v in value if v]
            return normalize_skill(value)
        return value

    @staticmethod
    def _handle_missing(
        output_path: str,
        source_path: str,
        required: bool,
        on_missing_default: str,
        output: Dict[str, Any],
    ) -> None:
        strategy = "error" if required else on_missing_default

        if strategy == "error":
            raise ProjectionError(
                f"Required field '{output_path}' (from '{source_path}') is missing from the candidate profile."
            )
        if strategy == "omit":
            return
        # strategy == "null"
        ProjectionEngine._set_by_path(output, output_path, None)

    @staticmethod
    def _set_by_path(output: Dict[str, Any], dotted_path: str, value: Any) -> None:
        """Write ``value`` into ``output`` at a dotted output path,
        creating intermediate dicts as needed (e.g. ``"contact.email"``
        creates ``{"contact": {"email": value}}``).
        """

        parts = dotted_path.split(".")
        current = output
        for part in parts[:-1]:
            current = current.setdefault(part, {})
        current[parts[-1]] = value

    @staticmethod
    def _validate_config_shape(config: Dict[str, Any]) -> None:
        if not isinstance(config, dict):
            raise ProjectionError("Projection config must be a JSON object.")
        if "fields" not in config:
            raise ProjectionError("Projection config missing required 'fields' key.")
        if not isinstance(config["fields"], list) or not config["fields"]:
            raise ProjectionError("Projection config 'fields' must be a non-empty list.")
        for field_config in config["fields"]:
            if not isinstance(field_config, dict):
                raise ProjectionError(f"Each projection field config must be an object, got: {field_config!r}")
