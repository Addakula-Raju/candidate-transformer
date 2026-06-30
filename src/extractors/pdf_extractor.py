"""Extractor for the unstructured "resume PDF" source.

Resumes have no fixed schema, so this extractor uses a layered heuristic
strategy rather than a single brittle regex:

    1. Extract raw text per page with ``pdfplumber``.
    2. Split the text into labeled sections (SUMMARY, SKILLS, EXPERIENCE,
       EDUCATION, ...) by detecting common section-header lines.
    3. Within each section, apply section-specific parsing rules.
    4. Fall back to whole-document regex scans for fields that are not
       reliably confined to one section (email, phone, links).

This mirrors how production resume parsers are typically built: no
single regex can reliably parse every resume layout, so the extractor
degrades gracefully -- any field it cannot confidently find is simply
left empty rather than guessed at, and a warning is recorded.

Robustness contract
--------------------
* Missing PDF path / non-existent file -> empty result + warning.
* Corrupted / unreadable PDF (raises inside pdfplumber) -> caught,
  empty result + warning. The pipeline never crashes.
* Empty PDF (zero pages or no extractable text) -> empty result + warning.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import List, Optional

import pdfplumber

from src.models.candidate import EducationEntry, ExperienceEntry, Location, RawCandidate, SourceType

logger = logging.getLogger("candidate_transformer.extractors.pdf")

_EMAIL_PATTERN = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PHONE_PATTERN = re.compile(r"\+?\(?\d[\d\s().-]{7,17}\d")
_LINKEDIN_PATTERN = re.compile(r"(?:https?://)?(?:www\.)?linkedin\.com/\S+", re.IGNORECASE)
_GITHUB_PATTERN = re.compile(r"(?:https?://)?(?:www\.)?github\.com/\S+", re.IGNORECASE)
_GENERIC_URL_PATTERN = re.compile(r"(?:https?://)?(?:www\.)?[A-Za-z0-9-]+\.[A-Za-z]{2,}(?:/\S*)?")

_SECTION_HEADERS = {
    "summary": ["summary", "profile", "objective", "about"],
    "skills": ["skills", "technical skills", "core competencies"],
    "experience": ["experience", "work experience", "employment history", "professional experience"],
    "education": ["education", "academic background", "qualifications"],
}

_DATE_RANGE_PATTERN = re.compile(
    r"(?P<start>[A-Za-z]{3,9}\.?\s+\d{4}|\d{4})\s*(?:-|–|—|to)\s*(?P<end>[A-Za-z]{3,9}\.?\s+\d{4}|\d{4}|present|current|ongoing)",
    re.IGNORECASE,
)

_LOCATION_HINT_PATTERN = re.compile(
    r"^(?P<city>[A-Za-z .]+),\s*(?P<region>[A-Za-z .]+)(?:,\s*(?P<country>[A-Za-z .]+))?$"
)


class PDFExtractor:
    """Extracts a :class:`RawCandidate` from a resume PDF file."""

    def extract(self, pdf_path: Optional[str]) -> RawCandidate:
        candidate = RawCandidate(source=SourceType.RESUME_PDF)

        if not pdf_path:
            candidate.extraction_warnings.append("No resume PDF path provided; skipping PDF source.")
            return candidate

        path = Path(pdf_path)
        if not path.exists():
            logger.warning("Resume PDF not found at '%s'.", pdf_path)
            candidate.extraction_warnings.append(f"Resume PDF not found: {pdf_path}")
            return candidate

        text = self._read_pdf_text(path, candidate)
        if not text or not text.strip():
            candidate.extraction_warnings.append("Resume PDF contained no extractable text.")
            return candidate

        lines = [line.strip() for line in text.splitlines() if line.strip()]
        sections = self._split_sections(lines)

        candidate.full_name = self._extract_name(lines)
        candidate.headline = self._extract_headline(lines, sections)
        candidate.location = self._extract_location(lines)
        candidate.emails = self._extract_all(_EMAIL_PATTERN, text)
        candidate.phones = self._extract_phones(text)
        candidate.links = self._extract_links(text)
        candidate.skills = self._extract_skills(sections.get("skills", []))
        candidate.experience = self._extract_experience(sections.get("experience", []))
        candidate.education = self._extract_education(sections.get("education", []))
        candidate.years_experience = self._estimate_years_experience(candidate.experience)

        if not candidate.emails:
            candidate.extraction_warnings.append("No email found in resume PDF.")
        if not candidate.skills:
            candidate.extraction_warnings.append("No skills section detected in resume PDF.")

        return candidate

    # -- low-level text extraction ----------------------------------------

    @staticmethod
    def _read_pdf_text(path: Path, candidate: RawCandidate) -> str:
        try:
            with pdfplumber.open(str(path)) as pdf:
                if len(pdf.pages) == 0:
                    candidate.extraction_warnings.append("Resume PDF has zero pages.")
                    return ""
                text_parts = []
                for page_number, page in enumerate(pdf.pages, start=1):
                    try:
                        page_text = page.extract_text() or ""
                    except Exception as exc:  # noqa: BLE001 - per-page defensive guard
                        logger.warning("Failed extracting text from page %d: %s", page_number, exc)
                        candidate.extraction_warnings.append(
                            f"Failed extracting text from page {page_number}: {exc}"
                        )
                        page_text = ""
                    text_parts.append(page_text)
                return "\n".join(text_parts)
        except Exception as exc:  # noqa: BLE001 - corrupted/unreadable PDF
            logger.warning("Could not open resume PDF '%s': %s", path, exc)
            candidate.extraction_warnings.append(f"Could not open resume PDF: {exc}")
            return ""

    # -- section splitting --------------------------------------------------

    def _split_sections(self, lines: List[str]) -> dict:
        sections: dict = {key: [] for key in _SECTION_HEADERS}
        current_section: Optional[str] = None

        for line in lines:
            matched_section = self._match_section_header(line)
            if matched_section:
                current_section = matched_section
                continue
            if current_section:
                sections[current_section].append(line)

        return sections

    @staticmethod
    def _match_section_header(line: str) -> Optional[str]:
        normalized = line.strip().lower().rstrip(":")
        for section, aliases in _SECTION_HEADERS.items():
            if normalized in aliases:
                return section
        return None

    # -- field-specific extraction -------------------------------------------

    @staticmethod
    def _extract_name(lines: List[str]) -> Optional[str]:
        for line in lines[:3]:
            if _EMAIL_PATTERN.search(line) or _PHONE_PATTERN.search(line):
                continue
            if PDFExtractor._match_section_header(line):
                continue
            words = line.split()
            if 1 <= len(words) <= 5 and all(w[0].isupper() or not w[0].isalpha() for w in words if w):
                return line
        return lines[0] if lines else None

    def _extract_headline(self, lines: List[str], sections: dict) -> Optional[str]:
        name = self._extract_name(lines)
        try:
            name_index = lines.index(name) if name in lines else -1
        except ValueError:
            name_index = -1

        for line in lines[name_index + 1 : name_index + 4]:
            if _EMAIL_PATTERN.search(line) or _PHONE_PATTERN.search(line):
                continue
            if _LOCATION_HINT_PATTERN.match(line):
                continue
            if self._match_section_header(line):
                break
            if "@" in line or "linkedin.com" in line.lower() or "github.com" in line.lower():
                continue
            return line

        if sections.get("summary"):
            return sections["summary"][0]
        return None

    @staticmethod
    def _extract_location(lines: List[str]) -> Location:
        for line in lines[:6]:
            match = _LOCATION_HINT_PATTERN.match(line)
            if match:
                return Location(
                    city=match.group("city").strip() if match.group("city") else None,
                    region=match.group("region").strip() if match.group("region") else None,
                    country=match.group("country").strip() if match.group("country") else None,
                )
        return Location()

    @staticmethod
    def _extract_all(pattern: re.Pattern, text: str) -> List[str]:
        seen: set = set()
        result: List[str] = []
        for match in pattern.findall(text):
            if match not in seen:
                seen.add(match)
                result.append(match)
        return result

    @staticmethod
    def _extract_phones(text: str) -> List[str]:
        candidates = _PHONE_PATTERN.findall(text)
        # The regex can match short numeric noise (e.g. years); require a
        # minimum digit count to reduce false positives.
        filtered = [c.strip() for c in candidates if len(re.sub(r"\D", "", c)) >= 10]
        seen: set = set()
        result: List[str] = []
        for phone in filtered:
            if phone not in seen:
                seen.add(phone)
                result.append(phone)
        return result

    @staticmethod
    def _extract_links(text: str):
        from src.models.candidate import Links

        linkedin_matches = _LINKEDIN_PATTERN.findall(text)
        github_matches = _GITHUB_PATTERN.findall(text)

        other: List[str] = []
        for url in _GENERIC_URL_PATTERN.findall(text):
            lowered = url.lower()
            if "linkedin.com" in lowered or "github.com" in lowered:
                continue
            if _EMAIL_PATTERN.fullmatch(url):
                continue
            if any(url in other for _ in [0]):
                continue
            other.append(url)

        return Links(
            linkedin=linkedin_matches[0] if linkedin_matches else None,
            github=github_matches[0] if github_matches else None,
            portfolio=None,
            other=list(dict.fromkeys(other))[:5],
        )

    @staticmethod
    def _extract_skills(skill_lines: List[str]) -> List[str]:
        if not skill_lines:
            return []
        joined = " ".join(skill_lines)
        tokens = re.split(r"[,•|/\n]", joined)
        return [token.strip() for token in tokens if token.strip()]

    @staticmethod
    def _extract_experience(experience_lines: List[str]) -> List[ExperienceEntry]:
        entries: List[ExperienceEntry] = []
        current_title_company: Optional[str] = None
        current_dates: Optional[tuple] = None
        current_description: List[str] = []

        def has_pending_entry() -> bool:
            return current_title_company is not None or current_dates is not None or bool(current_description)

        def flush() -> None:
            if not has_pending_entry():
                return
            title, company = PDFExtractor._split_title_company(current_title_company)
            entries.append(
                ExperienceEntry(
                    company=company,
                    title=title,
                    start_date=current_dates[0] if current_dates else None,
                    end_date=current_dates[1] if current_dates else None,
                    description=" ".join(current_description).strip() or None,
                    source=SourceType.RESUME_PDF,
                )
            )

        for line in experience_lines:
            date_match = _DATE_RANGE_PATTERN.search(line)

            if date_match:
                current_dates = (date_match.group("start"), date_match.group("end"))
                remainder = line[: date_match.start()].strip(" -|")
                if remainder and current_title_company is None:
                    current_title_company = remainder
            elif line.startswith(("-", "•", "*")):
                current_description.append(line.lstrip("-•* ").strip())
            else:
                # A plain text line: if an entry is already being built,
                # this line marks the start of the *next* job, so flush
                # the current one first. Otherwise it's this entry's
                # title/company line.
                if has_pending_entry():
                    flush()
                    current_title_company = line
                    current_dates = None
                    current_description = []
                else:
                    current_title_company = line

        flush()
        return [e for e in entries if e.company or e.title or e.description]

    @staticmethod
    def _split_title_company(raw: Optional[str]) -> tuple:
        if not raw:
            return None, None
        for separator in (" - ", " – ", " | ", ", "):
            if separator in raw:
                left, right = raw.split(separator, 1)
                return left.strip(), right.strip()
        return raw.strip(), None

    @staticmethod
    def _extract_education(education_lines: List[str]) -> List[EducationEntry]:
        entries: List[EducationEntry] = []
        pending_degree: Optional[str] = None
        pending_dates: Optional[tuple] = None

        for line in education_lines:
            date_match = _DATE_RANGE_PATTERN.search(line)
            dates = (date_match.group("start"), date_match.group("end")) if date_match else None
            text_part = (line[: date_match.start()] if date_match else line).strip(" -|")

            if dates and not text_part:
                # A standalone date-range line (e.g. "2022 - 2026") belongs
                # to whichever education entry is still open, rather than
                # starting a new (empty) entry of its own.
                if entries and not entries[-1].start_date and not entries[-1].end_date:
                    entries[-1].start_date, entries[-1].end_date = dates
                elif pending_degree is not None:
                    pending_dates = dates
                continue

            if pending_degree is None:
                pending_degree = text_part
                pending_dates = dates
            else:
                entries.append(
                    EducationEntry(
                        institution=text_part or None,
                        degree=pending_degree or None,
                        field_of_study=None,
                        start_date=(pending_dates or dates or (None, None))[0],
                        end_date=(dates or pending_dates or (None, None))[1],
                        source=SourceType.RESUME_PDF,
                    )
                )
                pending_degree = None
                pending_dates = None

        if pending_degree:
            entries.append(
                EducationEntry(
                    institution=None,
                    degree=pending_degree,
                    field_of_study=None,
                    start_date=pending_dates[0] if pending_dates else None,
                    end_date=pending_dates[1] if pending_dates else None,
                    source=SourceType.RESUME_PDF,
                )
            )

        return entries

    @staticmethod
    def _estimate_years_experience(experience: List[ExperienceEntry]) -> float:
        from src.normalizers.date_normalizer import normalize_date

        total_months = 0
        for entry in experience:
            start = normalize_date(entry.start_date)
            end = normalize_date(entry.end_date)
            if not start:
                continue
            try:
                start_year, start_month = (int(part) for part in start.split("-"))
            except ValueError:
                continue
            if end == "present" or end is None:
                from datetime import date

                end_year, end_month = date.today().year, date.today().month
            else:
                try:
                    end_year, end_month = (int(part) for part in end.split("-"))
                except ValueError:
                    continue
            months = (end_year - start_year) * 12 + (end_month - start_month)
            total_months += max(0, months)
        return round(total_months / 12, 1)
