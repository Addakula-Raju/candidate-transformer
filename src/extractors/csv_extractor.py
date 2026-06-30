"""Extractor for the structured "recruiter CSV" source.

Expected columns (case-insensitive, extra columns ignored):
    name, email, phone, current_company, title

Robustness contract
--------------------
* A missing file returns an *empty* extraction result with a warning --
  it never raises, so the pipeline can still proceed using the PDF
  source alone (per the assignment's "missing CSV" edge case).
* A malformed/corrupted individual row (e.g. wrong column count, binary
  garbage) is skipped with a warning; it does not abort the whole file.
* An empty CSV (header-only or zero bytes) yields an empty result.
"""

from __future__ import annotations

import csv
import logging
from pathlib import Path
from typing import List, Optional

from src.models.candidate import ExperienceEntry, Location, RawCandidate, SourceType

logger = logging.getLogger("candidate_transformer.extractors.csv")

# Maps lowercased CSV header -> canonical field name we care about.
_HEADER_ALIASES = {
    "name": "name",
    "full_name": "name",
    "candidate_name": "name",
    "email": "email",
    "email_address": "email",
    "phone": "phone",
    "phone_number": "phone",
    "mobile": "phone",
    "current_company": "current_company",
    "company": "current_company",
    "title": "title",
    "current_title": "title",
    "designation": "title",
}


class CSVExtractor:
    """Extracts a :class:`RawCandidate` from a recruiter CSV file.

    Only a single candidate row is expected per the assignment's sample
    schema (one recruiter record per pipeline run), so this extractor
    returns the *first* valid row found. This keeps the extractor's
    contract simple and symmetric with the PDF extractor (one source ->
    one ``RawCandidate``), while the row-iteration logic is still fully
    generic and would trivially extend to a batch mode.
    """

    def __init__(self, default_region: str = "IN") -> None:
        self._default_region = default_region

    def extract(self, csv_path: Optional[str]) -> RawCandidate:
        candidate = RawCandidate(source=SourceType.RECRUITER_CSV)

        if not csv_path:
            candidate.extraction_warnings.append("No CSV path provided; skipping CSV source.")
            return candidate

        path = Path(csv_path)
        if not path.exists():
            logger.warning("CSV file not found at '%s'.", csv_path)
            candidate.extraction_warnings.append(f"CSV file not found: {csv_path}")
            return candidate

        try:
            raw_text = path.read_text(encoding="utf-8-sig", errors="replace")
        except OSError as exc:
            logger.warning("Could not read CSV file '%s': %s", csv_path, exc)
            candidate.extraction_warnings.append(f"Could not read CSV file: {exc}")
            return candidate

        if not raw_text.strip():
            candidate.extraction_warnings.append("CSV file is empty.")
            return candidate

        try:
            reader = csv.DictReader(raw_text.splitlines())
            field_map = self._build_field_map(reader.fieldnames)
            rows = list(reader)
        except csv.Error as exc:
            logger.warning("CSV parsing error in '%s': %s", csv_path, exc)
            candidate.extraction_warnings.append(f"CSV parsing error: {exc}")
            return candidate

        if not field_map:
            candidate.extraction_warnings.append("CSV header did not match any known columns.")
            return candidate

        for row_number, row in enumerate(rows, start=2):  # header is line 1
            try:
                self._populate_from_row(candidate, row, field_map)
                break  # only the first usable row is consumed
            except Exception as exc:  # noqa: BLE001 - defensive: never crash on bad row
                logger.warning("Skipping corrupted CSV row %d in '%s': %s", row_number, csv_path, exc)
                candidate.extraction_warnings.append(f"Skipped corrupted row {row_number}: {exc}")
                continue

        return candidate

    @staticmethod
    def _build_field_map(fieldnames: Optional[List[str]]) -> dict:
        if not fieldnames:
            return {}
        mapping = {}
        for header in fieldnames:
            if header is None:
                continue
            key = header.strip().lower()
            if key in _HEADER_ALIASES:
                mapping[_HEADER_ALIASES[key]] = header
        return mapping

    @staticmethod
    def _populate_from_row(candidate: RawCandidate, row: dict, field_map: dict) -> None:
        def get(field: str) -> Optional[str]:
            header = field_map.get(field)
            if not header:
                return None
            value = row.get(header)
            return value.strip() if isinstance(value, str) else None

        name = get("name")
        if name:
            candidate.full_name = name

        email = get("email")
        if email:
            candidate.emails = [email]

        phone = get("phone")
        if phone:
            candidate.phones = [phone]

        company = get("current_company")
        title = get("title")
        if company or title:
            candidate.experience.append(
                ExperienceEntry(
                    company=company,
                    title=title,
                    start_date=None,
                    end_date="present",
                    source=SourceType.RECRUITER_CSV,
                )
            )
            if title:
                candidate.headline = title

        candidate.location = Location()
