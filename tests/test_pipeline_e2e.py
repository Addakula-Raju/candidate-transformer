"""End-to-end pipeline tests.

These exercise the full pipeline either via the in-process
``run_pipeline`` function or by invoking ``app.py`` as a subprocess,
covering the assignment's required edge cases:

    Missing CSV, Missing PDF, Empty PDF, Corrupted PDF, Invalid Phone,
    Duplicate Skills, Conflicting Names, Missing Config Field,
    Invalid Projection Path, Malformed JSON.
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from app import load_projection_config, parse_args, run_pipeline
from src.projection.projection_engine import ProjectionError

REPO_ROOT = Path(__file__).parent.parent
SAMPLE_CSV = REPO_ROOT / "sample_data" / "recruiter.csv"
SAMPLE_PDF = REPO_ROOT / "sample_data" / "sample_resume.pdf"


def _run_cli(args: list) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(REPO_ROOT / "app.py")] + args,
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
    )


class TestEndToEndInProcess:
    def test_full_pipeline_produces_valid_output(self, tmp_path: Path) -> None:
        output_path = tmp_path / "result.json"
        args = parse_args(
            ["--csv", str(SAMPLE_CSV), "--resume", str(SAMPLE_PDF), "--output", str(output_path)]
        )
        exit_code = run_pipeline(args)
        assert exit_code == 0
        assert output_path.exists()

        data = json.loads(output_path.read_text())
        assert data["full_name"] == "Raju Kumar"
        assert "overall_confidence" in data
        assert 0.0 <= data["overall_confidence"] <= 1.0

    def test_missing_csv_still_produces_output(self, tmp_path: Path) -> None:
        output_path = tmp_path / "result.json"
        args = parse_args(["--resume", str(SAMPLE_PDF), "--output", str(output_path)])
        exit_code = run_pipeline(args)
        assert exit_code == 0
        data = json.loads(output_path.read_text())
        assert data["full_name"] == "Raju Kumar"

    def test_missing_pdf_still_produces_output(self, tmp_path: Path) -> None:
        output_path = tmp_path / "result.json"
        args = parse_args(["--csv", str(SAMPLE_CSV), "--output", str(output_path)])
        exit_code = run_pipeline(args)
        assert exit_code == 0
        data = json.loads(output_path.read_text())
        assert data["full_name"] == "Raju Kumar"

    def test_no_sources_at_all_fails_gracefully(self, tmp_path: Path) -> None:
        output_path = tmp_path / "result.json"
        args = parse_args(["--output", str(output_path)])
        exit_code = run_pipeline(args)
        assert exit_code == 1
        assert not output_path.exists()

    def test_empty_pdf_does_not_crash_pipeline(self, tmp_path: Path) -> None:
        empty_pdf = tmp_path / "empty.pdf"
        empty_pdf.write_bytes(b"")
        output_path = tmp_path / "result.json"
        args = parse_args(
            ["--csv", str(SAMPLE_CSV), "--resume", str(empty_pdf), "--output", str(output_path)]
        )
        exit_code = run_pipeline(args)
        assert exit_code == 0
        data = json.loads(output_path.read_text())
        assert data["full_name"] == "Raju Kumar"  # falls back to CSV name

    def test_corrupted_pdf_does_not_crash_pipeline(self, tmp_path: Path) -> None:
        corrupt_pdf = tmp_path / "corrupt.pdf"
        corrupt_pdf.write_text("definitely not a pdf")
        output_path = tmp_path / "result.json"
        args = parse_args(
            ["--csv", str(SAMPLE_CSV), "--resume", str(corrupt_pdf), "--output", str(output_path)]
        )
        exit_code = run_pipeline(args)
        assert exit_code == 0

    def test_invalid_phone_in_csv_is_dropped_not_fatal(self, tmp_path: Path) -> None:
        csv_path = tmp_path / "recruiter.csv"
        csv_path.write_text("name,email,phone\nJohn Doe,john@example.com,not-a-real-phone\n")
        output_path = tmp_path / "result.json"
        args = parse_args(["--csv", str(csv_path), "--output", str(output_path)])
        exit_code = run_pipeline(args)
        assert exit_code == 0
        data = json.loads(output_path.read_text())
        assert data.get("phone") is None

    def test_duplicate_skills_across_sources_deduplicated(self, tmp_path: Path) -> None:
        # Resume already supplies duplicate-ish skill tokens (handled by
        # the skill normalizer); confirm the final output has no dupes.
        output_path = tmp_path / "result.json"
        args = parse_args(
            ["--csv", str(SAMPLE_CSV), "--resume", str(SAMPLE_PDF), "--output", str(output_path)]
        )
        run_pipeline(args)
        data = json.loads(output_path.read_text())
        assert len(data["skills"]) == len(set(data["skills"]))

    def test_conflicting_names_resolved_in_full_pipeline(self, tmp_path: Path) -> None:
        csv_path = tmp_path / "recruiter.csv"
        csv_path.write_text("name,email\nRaj K,raj@example.com\n")
        output_path = tmp_path / "result.json"
        args = parse_args(
            ["--csv", str(csv_path), "--resume", str(SAMPLE_PDF), "--output", str(output_path)]
        )
        exit_code = run_pipeline(args)
        assert exit_code == 0
        data = json.loads(output_path.read_text())
        # "Raju Kumar" (resume) is longer than "Raj K" (csv) -> wins.
        assert data["full_name"] == "Raju Kumar"

    def test_missing_required_config_field_fails_gracefully(self, tmp_path: Path) -> None:
        config_path = tmp_path / "config.json"
        config_path.write_text(json.dumps({"fields": [{"path": "ghost_field", "required": True}]}))
        output_path = tmp_path / "result.json"
        args = parse_args(
            [
                "--csv",
                str(SAMPLE_CSV),
                "--resume",
                str(SAMPLE_PDF),
                "--config",
                str(config_path),
                "--output",
                str(output_path),
            ]
        )
        exit_code = run_pipeline(args)
        assert exit_code == 1
        assert not output_path.exists()

    def test_invalid_projection_path_falls_back_to_missing_strategy(self, tmp_path: Path) -> None:
        config_path = tmp_path / "config.json"
        config_path.write_text(
            json.dumps({"fields": [{"path": "ghost", "from": "skills[].nonexistent_attr"}]})
        )
        output_path = tmp_path / "result.json"
        args = parse_args(
            [
                "--csv",
                str(SAMPLE_CSV),
                "--resume",
                str(SAMPLE_PDF),
                "--config",
                str(config_path),
                "--output",
                str(output_path),
            ]
        )
        exit_code = run_pipeline(args)
        assert exit_code == 0

    def test_malformed_config_json_raises_projection_error(self, tmp_path: Path) -> None:
        config_path = tmp_path / "config.json"
        config_path.write_text("{not valid json")
        with pytest.raises(ProjectionError):
            load_projection_config(str(config_path), __import__("logging").getLogger("test"))

    def test_missing_config_file_falls_back_to_default(self, tmp_path: Path) -> None:
        import logging

        config = load_projection_config(str(tmp_path / "does_not_exist.json"), logging.getLogger("test"))
        assert "fields" in config


class TestEndToEndCLI:
    def test_cli_prints_all_required_checkpoints(self, tmp_path: Path) -> None:
        output_path = tmp_path / "result.json"
        result = _run_cli(
            ["--csv", str(SAMPLE_CSV), "--resume", str(SAMPLE_PDF), "--output", str(output_path)]
        )
        assert result.returncode == 0
        for checkpoint in [
            "Sources Loaded",
            "Extraction Complete",
            "Normalization Complete",
            "Merge Complete",
            "Validation Passed",
            "Output Saved",
        ]:
            assert checkpoint in result.stdout, f"Missing checkpoint: {checkpoint}"

    def test_cli_with_custom_projection_config(self, tmp_path: Path) -> None:
        output_path = tmp_path / "result.json"
        result = _run_cli(
            [
                "--csv",
                str(SAMPLE_CSV),
                "--resume",
                str(SAMPLE_PDF),
                "--config",
                str(REPO_ROOT / "config" / "projection.json"),
                "--output",
                str(output_path),
            ]
        )
        assert result.returncode == 0
        data = json.loads(output_path.read_text())
        assert "candidate_id" in data
        assert "skills" in data

    def test_cli_never_crashes_with_raw_traceback_on_bad_args(self) -> None:
        result = _run_cli(["--output", "/tmp/whatever.json"])
        assert result.returncode == 1
        assert "Traceback" not in result.stderr
