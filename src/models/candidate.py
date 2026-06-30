"""Canonical data models for the Multi-Source Candidate Data Transformer.

This module defines the canonical schema that every extracted, normalized
and merged candidate record is coerced into. Using Pydantic gives us:

    * Declarative validation (types, defaults, required fields)
    * Free JSON (de)serialization via ``model_dump`` / ``model_validate``
    * A single source of truth for the schema, instead of duplicating
      field definitions across extractors, mergers and validators.

Design notes
------------
The models intentionally separate *raw* extraction output (``RawCandidate``)
from the *canonical* merged output (``CandidateProfile``). Extractors never
produce a fully-formed ``CandidateProfile`` themselves -- they only know
about a single source. The merge layer is the only place that is allowed
to construct a ``CandidateProfile``.
"""

from __future__ import annotations

from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator


class SourceType(str, Enum):
    """Enumerates every input source type the pipeline understands.

    Using a closed enum (rather than a bare string) means typos such as
    ``"resume_pdg"`` are caught at construction time instead of silently
    producing a record nobody can attribute.
    """

    RECRUITER_CSV = "recruiter_csv"
    RESUME_PDF = "resume_pdf"


class ExtractionMethod(str, Enum):
    """How a particular field value was obtained."""

    DIRECT_EXTRACTION = "direct_extraction"
    REGEX_MATCH = "regex_match"
    HEURISTIC = "heuristic"
    DEFAULT = "default"
    MERGE_UNION = "merge_union"
    MERGE_PRIORITY = "merge_priority"


class Location(BaseModel):
    """Geographic location of a candidate."""

    city: Optional[str] = None
    region: Optional[str] = None
    country: Optional[str] = None

    def is_empty(self) -> bool:
        return not any([self.city, self.region, self.country])


class Links(BaseModel):
    """External profile links discovered for a candidate."""

    linkedin: Optional[str] = None
    github: Optional[str] = None
    portfolio: Optional[str] = None
    other: List[str] = Field(default_factory=list)


class Skill(BaseModel):
    """A single canonicalized skill with confidence and provenance."""

    name: str
    confidence: float = 0.0
    sources: List[SourceType] = Field(default_factory=list)

    @field_validator("confidence")
    @classmethod
    def _clamp_confidence(cls, value: float) -> float:
        return max(0.0, min(1.0, value))


class ExperienceEntry(BaseModel):
    """A single work-experience entry."""

    company: Optional[str] = None
    title: Optional[str] = None
    start_date: Optional[str] = None  # Normalized to YYYY-MM
    end_date: Optional[str] = None  # Normalized to YYYY-MM or "present"
    description: Optional[str] = None
    source: Optional[SourceType] = None

    def dedup_key(self) -> tuple:
        return (
            (self.company or "").strip().lower(),
            (self.title or "").strip().lower(),
            (self.start_date or "").strip().lower(),
        )


class EducationEntry(BaseModel):
    """A single education entry."""

    institution: Optional[str] = None
    degree: Optional[str] = None
    field_of_study: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    source: Optional[SourceType] = None

    def dedup_key(self) -> tuple:
        return (
            (self.institution or "").strip().lower(),
            (self.degree or "").strip().lower(),
        )


class ProvenanceEntry(BaseModel):
    """Tracks where a single field's value came from.

    The assignment's example shape is ``{"field", "source", "method"}``.
    We add an optional ``value_summary`` (truncated) purely to make the
    provenance log human-auditable without re-deriving it from the
    candidate object.
    """

    field: str
    source: SourceType
    method: ExtractionMethod
    value_summary: Optional[str] = None


class RawCandidate(BaseModel):
    """Output of a single extractor (CSV or PDF), before merging.

    This is intentionally a "loose" model: extractors fill in whatever
    they could find and leave the rest ``None`` / empty. The merge layer
    is responsible for combining one-or-more ``RawCandidate`` instances
    into a single canonical ``CandidateProfile``.
    """

    source: SourceType
    full_name: Optional[str] = None
    emails: List[str] = Field(default_factory=list)
    phones: List[str] = Field(default_factory=list)
    location: Location = Field(default_factory=Location)
    links: Links = Field(default_factory=Links)
    headline: Optional[str] = None
    years_experience: Optional[float] = None
    skills: List[str] = Field(default_factory=list)
    experience: List[ExperienceEntry] = Field(default_factory=list)
    education: List[EducationEntry] = Field(default_factory=list)
    extraction_warnings: List[str] = Field(default_factory=list)


class CandidateProfile(BaseModel):
    """The canonical, merged candidate profile.

    Mirrors the JSON shape specified in the assignment exactly so that
    ``model_dump(mode="json")`` produces a schema-compliant document.
    """

    candidate_id: str
    full_name: str = ""
    emails: List[str] = Field(default_factory=list)
    phones: List[str] = Field(default_factory=list)
    location: Location = Field(default_factory=Location)
    links: Links = Field(default_factory=Links)
    headline: str = ""
    years_experience: float = 0.0
    skills: List[Skill] = Field(default_factory=list)
    experience: List[ExperienceEntry] = Field(default_factory=list)
    education: List[EducationEntry] = Field(default_factory=list)
    provenance: List[ProvenanceEntry] = Field(default_factory=list)
    overall_confidence: float = 0.0

    def to_canonical_dict(self) -> dict:
        """Return the canonical JSON-serializable dict (enums -> str)."""
        return self.model_dump(mode="json")
