#!/usr/bin/env python3


from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import Any, Dict, Optional

from src.confidence.confidence_engine import ConfidenceEngine
from src.extractors.csv_extractor import CSVExtractor
from src.extractors.pdf_extractor import PDFExtractor
from src.merger.profile_merger import ProfileMerger
from src.normalizers.record_normalizer import RecordNormalizer
from src.projection.projection_engine import ProjectionEngine, ProjectionError
from src.utils.helpers import configure_logging
from src.validation.schema_validator import SchemaValidator

DEFAULT_PROJECTION_CONFIG: Dict[str, Any] = {
    "fields": [
        {"path": "candidate_id", "from": "candidate_id", "required": True},
        {"path": "full_name", "from": "full_name", "required": True},
        {"path": "primary_email", "from": "emails[0]"},
        {"path": "phone", "from": "phones[0]", "normalize": "E164"},
        {"path": "headline", "from": "headline"},
        {"path": "location", "from": "location"},
        {"path": "skills", "from": "skills[].name", "normalize": "canonical"},
        {"path": "years_experience", "from": "years_experience"},
    ],
    "include_confidence": True,
    "on_missing": "null",
}


def parse_args(argv: Optional[list] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="app.py",
        description="Multi-Source Candidate Data Transformer: merges a recruiter CSV and a resume PDF "
        "into a canonical, confidence-scored candidate profile.",
    )
    parser.add_argument("--csv", dest="csv_path", default=None, help="Path to the recruiter CSV file.")
    parser.add_argument("--resume", dest="resume_path", default=None, help="Path to the resume PDF file.")
    parser.add_argument(
        "--config",
        dest="config_path",
        default=None,
        help="Path to a projection config JSON file. If omitted, a sensible built-in default is used.",
    )
    parser.add_argument("--output", dest="output_path", required=True, help="Path to write the output JSON file.")
    parser.add_argument("--verbose", action="store_true", help="Enable verbose (DEBUG-level) logging.")
    return parser.parse_args(argv)


def load_projection_config(config_path: Optional[str], logger: logging.Logger) -> Dict[str, Any]:
    """Loads the projection config from disk, falling back to the
    built-in default on a missing path, and raising :class:`ProjectionError`
    on malformed JSON so the caller can report a clean error.
    """

    if not config_path:
        logger.info("No --config provided; using the built-in default projection config.")
        return DEFAULT_PROJECTION_CONFIG

    path = Path(config_path)
    if not path.exists():
        logger.warning(
            "Projection config file not found at '%s'; falling back to the built-in default.", config_path
        )
        return DEFAULT_PROJECTION_CONFIG

    try:
        raw_text = path.read_text(encoding="utf-8")
    except OSError as exc:
        logger.warning("Could not read projection config '%s': %s. Using default config.", config_path, exc)
        return DEFAULT_PROJECTION_CONFIG

    try:
        return json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise ProjectionError(f"Projection config '{config_path}' contains malformed JSON: {exc}") from exc


def run_pipeline(args: argparse.Namespace) -> int:
    logger = configure_logging(args.verbose)

    if not args.csv_path and not args.resume_path:
        logger.error("At least one of --csv or --resume must be provided; nothing to process.")
        return 1

    # -- Stage: Detection + Extraction --------------------------------------
    csv_extractor = CSVExtractor()
    pdf_extractor = PDFExtractor()
    csv_raw = csv_extractor.extract(args.csv_path)
    pdf_raw = pdf_extractor.extract(args.resume_path)
    print("[OK] Sources Loaded")

    for warning in csv_raw.extraction_warnings:
        logger.warning("[recruiter_csv] %s", warning)
    for warning in pdf_raw.extraction_warnings:
        logger.warning("[resume_pdf] %s", warning)
    print("[OK] Extraction Complete")


    # -- Stage: Normalization -------------------------------------------------
    normalizer = RecordNormalizer()
    csv_normalized = normalizer.normalize(csv_raw)
    pdf_normalized = normalizer.normalize(pdf_raw)
    print("[OK] Normalization Complete")

    # -- Stage: Merge + Conflict Resolution -----------------------------------
    merger = ProfileMerger()
    profile, merge_report = merger.merge(csv_normalized, pdf_normalized)
    print("[OK] Merge Complete")

    # -- Stage: Confidence Engine ---------------------------------------------
    confidence_engine = ConfidenceEngine()
    confidence_engine.score(profile, merge_report)
    logger.info("Overall confidence score: %.4f", profile.overall_confidence)

    # -- Stage: Schema Validation (canonical) ---------------------------------
    validator = SchemaValidator()
    canonical_dict = profile.to_canonical_dict()
    canonical_result = validator.validate_canonical(canonical_dict)
    if not canonical_result.is_valid:
        for error in canonical_result.errors:
            logger.error("Canonical schema violation: %s", error)
        logger.error("Canonical schema validation failed; aborting before projection.")
        return 1

    # -- Stage: Projection ------------------------------------------------------
    try:
        projection_config = load_projection_config(args.config_path, logger)
        projection_engine = ProjectionEngine()
        projected_output = projection_engine.project(profile, projection_config)
    except ProjectionError as exc:
        logger.error("Projection failed: %s", exc)
        return 1

    # -- Stage: Schema Validation (projected output) -----------------------------
    projected_result = validator.validate_projection(projected_output, projection_config)
    if not projected_result.is_valid:
        for error in projected_result.errors:
            logger.error("Projected output schema violation: %s", error)
        logger.error("Projected output schema validation failed.")
        return 1
    print("[OK] Validation Passed")

    # -- Stage: Output -------------------------------------------------------
    try:
        output_path = Path(args.output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(projected_output, indent=2, ensure_ascii=False), encoding="utf-8")
    except OSError as exc:
        logger.error("Could not write output file '%s': %s", args.output_path, exc)
        return 1
    print("[OK] Output Saved")
    logger.info("Output written to '%s'.", args.output_path)

    return 0


def main(argv: Optional[list] = None) -> int:
    args = parse_args(argv)
    try:
        return run_pipeline(args)
    except Exception as exc:  # noqa: BLE001 - last-resort guard: never crash with a raw traceback
        logging.getLogger("candidate_transformer").exception("Unexpected pipeline error.")
        print(f"[ERROR] Unexpected error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
