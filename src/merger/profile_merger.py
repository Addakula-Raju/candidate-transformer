"""Merge Layer.

Combines two already-normalized :class:`RawCandidate` instances (one per
source) into a single canonical :class:`CandidateProfile`, following the
assignment's explicit merge policy:

    * Name      -> longest valid name wins
    * Email     -> union, deduplicated
    * Phone     -> union, deduplicated (already E.164-normalized upstream)
    * Skills    -> union, deduplicated (already canonicalized upstream)
    * Headline  -> resume wins
    * Location  -> resume wins
    * Experience -> merge + deduplicate
    * Education  -> merge + deduplicate

All decisions are deterministic: given the same two inputs, the merger
always produces the same output, which is a hard requirement from the
assignment ("All merge decisions must be deterministic").

This module delegates actual conflict-breaking logic to
:mod:`conflict_resolver` and limits itself to orchestration: iterating
fields, calling the resolver, recording provenance, and assembling the
:class:`MergeReport` that the confidence engine consumes downstream.
"""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass, field
from typing import Dict, List, Tuple

from src.merger.conflict_resolver import (
    MergeFieldStatus,
    resolve_location,
    resolve_name,
    resolve_priority_text,
)
from src.models.candidate import (
    CandidateProfile,
    EducationEntry,
    ExperienceEntry,
    ExtractionMethod,
    RawCandidate,
    Skill,
    SourceType,
)
from src.provenance.provenance_tracker import ProvenanceTracker


@dataclass
class MergeReport:
    """Per-field merge outcome, consumed by the Confidence Engine.

    ``field_status`` maps a canonical field name to how its value was
    determined (agreement / conflict / single source / missing).
    ``skill_sources`` maps each canonicalized skill name to the set of
    sources that mentioned it -- this drives per-skill confidence.
    """

    field_status: Dict[str, MergeFieldStatus] = field(default_factory=dict)
    skill_sources: Dict[str, List[SourceType]] = field(default_factory=dict)


class ProfileMerger:
    """Merges normalized CSV and PDF records into a canonical profile."""

    def merge(self, csv_record: RawCandidate, pdf_record: RawCandidate) -> Tuple[CandidateProfile, MergeReport]:
        report = MergeReport()
        profile = CandidateProfile(candidate_id=self._generate_candidate_id(csv_record, pdf_record))
        tracker = ProvenanceTracker(profile)

        self._merge_name(csv_record, pdf_record, profile, report, tracker)
        self._merge_emails(csv_record, pdf_record, profile, report, tracker)
        self._merge_phones(csv_record, pdf_record, profile, report, tracker)
        self._merge_headline(csv_record, pdf_record, profile, report, tracker)
        self._merge_location(csv_record, pdf_record, profile, report, tracker)
        self._merge_skills(csv_record, pdf_record, profile, report, tracker)
        self._merge_experience(csv_record, pdf_record, profile, report, tracker)
        self._merge_education(csv_record, pdf_record, profile, report, tracker)
        self._merge_years_experience(csv_record, pdf_record, profile, report, tracker)

        return profile, report

    # -- candidate identity ---------------------------------------------------

    @staticmethod
    def _generate_candidate_id(csv_record: RawCandidate, pdf_record: RawCandidate) -> str:
        """Deterministic candidate ID derived from identifying fields.

        Hashing the union of (lowercased) emails and phones means
        re-running the pipeline on the same two source files always
        yields the same ``candidate_id`` -- important for idempotent
        re-processing in a real ingestion system. Falls back to a random
        UUID only when no identifying field is available at all.
        """

        identity_parts = sorted(
            set(csv_record.emails)
            | set(pdf_record.emails)
            | set(csv_record.phones)
            | set(pdf_record.phones)
        )
        if identity_parts:
            digest = hashlib.sha256("|".join(identity_parts).encode("utf-8")).hexdigest()
            return f"cand_{digest[:16]}"
        return f"cand_{uuid.uuid4().hex[:16]}"

    # -- field mergers ---------------------------------------------------------

    @staticmethod
    def _merge_name(csv_record, pdf_record, profile, report, tracker) -> None:
        name, status, source = resolve_name(csv_record.full_name, pdf_record.full_name)
        profile.full_name = name
        report.field_status["full_name"] = status
        if source:
            tracker.record("full_name", source, ExtractionMethod.MERGE_PRIORITY, name)

    @staticmethod
    def _merge_emails(csv_record, pdf_record, profile, report, tracker) -> None:
        merged = list(dict.fromkeys(csv_record.emails + pdf_record.emails))
        profile.emails = merged
        report.field_status["emails"] = (
            MergeFieldStatus.MISSING
            if not merged
            else MergeFieldStatus.AGREEMENT
            if csv_record.emails and pdf_record.emails and set(csv_record.emails) == set(pdf_record.emails)
            else MergeFieldStatus.SINGLE_SOURCE
            if not (csv_record.emails and pdf_record.emails)
            else MergeFieldStatus.CONFLICT
        )
        for email in merged:
            source = SourceType.RESUME_PDF if email in pdf_record.emails else SourceType.RECRUITER_CSV
            tracker.record("emails", source, ExtractionMethod.MERGE_UNION, email)

    @staticmethod
    def _merge_phones(csv_record, pdf_record, profile, report, tracker) -> None:
        merged = list(dict.fromkeys(csv_record.phones + pdf_record.phones))
        profile.phones = merged
        report.field_status["phones"] = (
            MergeFieldStatus.MISSING
            if not merged
            else MergeFieldStatus.AGREEMENT
            if csv_record.phones and pdf_record.phones and set(csv_record.phones) == set(pdf_record.phones)
            else MergeFieldStatus.SINGLE_SOURCE
            if not (csv_record.phones and pdf_record.phones)
            else MergeFieldStatus.CONFLICT
        )
        for phone in merged:
            source = SourceType.RESUME_PDF if phone in pdf_record.phones else SourceType.RECRUITER_CSV
            tracker.record("phones", source, ExtractionMethod.MERGE_UNION, phone)

    @staticmethod
    def _merge_headline(csv_record, pdf_record, profile, report, tracker) -> None:
        headline, status, source = resolve_priority_text(csv_record.headline, pdf_record.headline)
        profile.headline = headline
        report.field_status["headline"] = status
        if source:
            tracker.record("headline", source, ExtractionMethod.MERGE_PRIORITY, headline)

    @staticmethod
    def _merge_location(csv_record, pdf_record, profile, report, tracker) -> None:
        location, status, source = resolve_location(csv_record.location, pdf_record.location)
        profile.location = location
        report.field_status["location"] = status
        if source:
            tracker.record("location", source, ExtractionMethod.MERGE_PRIORITY, location.model_dump())

    @staticmethod
    def _merge_skills(csv_record, pdf_record, profile, report, tracker) -> None:
        skill_sources: Dict[str, List[SourceType]] = {}
        for skill_name in csv_record.skills:
            skill_sources.setdefault(skill_name, []).append(SourceType.RECRUITER_CSV)
        for skill_name in pdf_record.skills:
            skill_sources.setdefault(skill_name, []).append(SourceType.RESUME_PDF)

        ordered_names = list(dict.fromkeys(csv_record.skills + pdf_record.skills))
        profile.skills = [Skill(name=name, confidence=0.0, sources=skill_sources[name]) for name in ordered_names]
        report.skill_sources = skill_sources

        for name in ordered_names:
            for source in skill_sources[name]:
                tracker.record("skills", source, ExtractionMethod.MERGE_UNION, name)

    @staticmethod
    def _merge_experience(csv_record, pdf_record, profile, report, tracker) -> None:
        merged: List[ExperienceEntry] = []
        seen_keys: set = set()
        for entry in pdf_record.experience + csv_record.experience:
            key = entry.dedup_key()
            if key in seen_keys:
                continue
            seen_keys.add(key)
            merged.append(entry)
        profile.experience = merged
        report.field_status["experience"] = (
            MergeFieldStatus.MISSING
            if not merged
            else MergeFieldStatus.SINGLE_SOURCE
            if not (csv_record.experience and pdf_record.experience)
            else MergeFieldStatus.AGREEMENT
        )
        for entry in merged:
            if entry.source:
                tracker.record("experience", entry.source, ExtractionMethod.MERGE_UNION, entry.title)

    @staticmethod
    def _merge_education(csv_record, pdf_record, profile, report, tracker) -> None:
        merged: List[EducationEntry] = []
        seen_keys: set = set()
        for entry in pdf_record.education + csv_record.education:
            key = entry.dedup_key()
            if key in seen_keys:
                continue
            seen_keys.add(key)
            merged.append(entry)
        profile.education = merged
        report.field_status["education"] = (
            MergeFieldStatus.MISSING
            if not merged
            else MergeFieldStatus.SINGLE_SOURCE
            if not (csv_record.education and pdf_record.education)
            else MergeFieldStatus.AGREEMENT
        )
        for entry in merged:
            if entry.source:
                tracker.record("education", entry.source, ExtractionMethod.MERGE_UNION, entry.degree)

    @staticmethod
    def _merge_years_experience(csv_record, pdf_record, profile, report, tracker) -> None:
        if pdf_record.years_experience:
            profile.years_experience = pdf_record.years_experience
            report.field_status["years_experience"] = MergeFieldStatus.SINGLE_SOURCE
            tracker.record(
                "years_experience", SourceType.RESUME_PDF, ExtractionMethod.HEURISTIC, pdf_record.years_experience
            )
        else:
            profile.years_experience = 0.0
            report.field_status["years_experience"] = MergeFieldStatus.MISSING
