# Multi-Source Candidate Data Transformer

A production-grade pipeline that ingests candidate data from multiple, structurally different sources — a recruiter CSV (structured) and a resume PDF (unstructured) — normalizes both to a single canonical schema, merges them with explicit conflict resolution, computes explainable confidence scores, and emits a configurable projected output.

Built as the Eightfold Engineering Intern Assignment submission.

---

## Table of Contents

1. [Overview](#overview)
2. [Architecture](#architecture)
3. [Installation](#installation)
4. [Run Instructions](#run-instructions)
5. [Project Structure](#project-structure)
6. [Example Input](#example-input)
7. [Example Output](#example-output)
8. [Design Decisions](#design-decisions)
9. [Merge Strategy](#merge-strategy)
10. [Confidence Scoring](#confidence-scoring)
11. [Projection Layer](#projection-layer)
12. [Schema Validation](#schema-validation)
13. [Provenance Tracking](#provenance-tracking)
14. [Edge Cases](#edge-cases)
15. [Assumptions](#assumptions)
16. [Tradeoffs](#tradeoffs)
17. [Testing](#testing)
18. [Coverage Report](#coverage-report)
19. [Assignment Requirement Coverage](#assignment-requirement-coverage)
20. [Future Improvements](#future-improvements)

---

## Overview

```
Recruiter CSV + Resume PDF
        │
        ▼
[Detection] → [Extraction] → [Normalization] → [Merge + Conflict Resolution]
                                                         │
                                        [Confidence Engine] → [Projection]
                                                         │
                                              [Schema Validation]
                                                         │
                                                  output/result.json
```

The pipeline handles every stage as a **separate module** following SOLID principles. Every stage is independently testable. The system never crashes — even on corrupted inputs, missing files, or malformed configurations.

---

## Architecture

| Layer | Module | Responsibility |
|-------|--------|----------------|
| Detection | `app.py` | Source type identification via CLI arguments |
| Extraction | `csv_extractor.py`, `pdf_extractor.py` | Raw field extraction per source |
| Normalization | `record_normalizer.py`, `phone_normalizer.py`, `skill_normalizer.py`, `date_normalizer.py` | E.164 phones, canonical skills, `YYYY-MM` dates |
| Merge | `profile_merger.py`, `conflict_resolver.py` | Deterministic field-level merge with explicit conflict tracking |
| Confidence | `confidence_engine.py` | Per-field and per-skill confidence scoring |
| Provenance | `provenance_tracker.py` | Full audit trail — every field is traceable |
| Projection | `projection_engine.py` | Runtime field selection, renaming, path remapping |
| Validation | `schema_validator.py` | JSON Schema Draft 7 validation for canonical and projected output |
| Models | `candidate.py` | Pydantic v2 canonical data models |

---

## Installation

**Requirements:** Python 3.11+

```bash
# 1. Clone / unzip the repository
cd candidate-transformer

# 2. Create a virtual environment (recommended)
python3 -m venv .venv
source .venv/bin/activate       # Linux / macOS
# .venv\Scripts\activate        # Windows

# 3. Install dependencies
pip install -r requirements.txt

# 4. Generate the sample resume PDF fixture (run once)
python3 scripts/generate_sample_resume.py
```

---

## Run Instructions

### Full pipeline (CSV + PDF)

```bash
python app.py \
  --csv sample_data/recruiter.csv \
  --resume sample_data/sample_resume.pdf \
  --config config/projection.json \
  --output output/result.json
```

**Expected terminal output:**

```
✓ Sources Loaded
✓ Extraction Complete
✓ Normalization Complete
✓ Merge Complete
✓ Validation Passed
✓ Output Saved
```

### CSV only (no PDF)

```bash
python app.py --csv sample_data/recruiter.csv --output output/result.json
```

### PDF only (no CSV)

```bash
python app.py --resume sample_data/sample_resume.pdf --output output/result.json
```

### Verbose / debug logging

```bash
python app.py --csv sample_data/recruiter.csv --resume sample_data/sample_resume.pdf \
  --output output/result.json --verbose
```

### All CLI arguments

| Argument | Required | Description |
|----------|----------|-------------|
| `--csv` | No | Path to recruiter CSV file |
| `--resume` | No | Path to resume PDF file |
| `--config` | No | Path to projection config JSON (uses built-in default if omitted) |
| `--output` | **Yes** | Path to write the output JSON file |
| `--verbose` | No | Enable DEBUG-level logging |

At least one of `--csv` or `--resume` must be provided.

---

## Project Structure

```
candidate-transformer/
│
├── app.py                          # CLI entry point + pipeline orchestrator
├── requirements.txt
├── README.md
│
├── config/
│   └── projection.json             # Runtime projection configuration
│
├── docs/
│   └── technical_design.md         # Full design document
│
├── sample_data/
│   ├── recruiter.csv               # Structured source example
│   └── sample_resume.pdf           # Unstructured source example (generated)
│
├── scripts/
│   └── generate_sample_resume.py   # Fixture generator (run once)
│
├── src/
│   ├── models/
│   │   └── candidate.py            # Pydantic canonical data models
│   │
│   ├── extractors/
│   │   ├── csv_extractor.py        # Structured source extractor
│   │   └── pdf_extractor.py        # Unstructured source extractor
│   │
│   ├── normalizers/
│   │   ├── phone_normalizer.py     # E.164 normalization
│   │   ├── skill_normalizer.py     # Canonical skill mapping
│   │   ├── date_normalizer.py      # YYYY-MM date normalization
│   │   └── record_normalizer.py    # Per-record normalization orchestrator
│   │
│   ├── merger/
│   │   ├── profile_merger.py       # Multi-source merge orchestrator
│   │   └── conflict_resolver.py    # Field-level conflict resolution rules
│   │
│   ├── confidence/
│   │   └── confidence_engine.py    # Confidence scoring engine
│   │
│   ├── projection/
│   │   └── projection_engine.py    # Runtime output projection
│   │
│   ├── validation/
│   │   └── schema_validator.py     # JSON Schema validation (canonical + projected)
│   │
│   ├── provenance/
│   │   └── provenance_tracker.py   # Field-level audit trail
│   │
│   └── utils/
│       └── helpers.py              # Logging config, dotted-path accessor
│
├── tests/
│   ├── test_phone_normalization.py
│   ├── test_skill_normalization.py
│   ├── test_merge_policy.py
│   ├── test_confidence_scoring.py
│   ├── test_projection.py
│   ├── test_schema_validation.py
│   ├── test_extractors.py
│   └── test_pipeline_e2e.py        # End-to-end + edge case tests
│
└── output/                         # Output directory (created automatically)
```

---

## Example Input

### `sample_data/recruiter.csv`

```csv
name,email,phone,current_company,title
Raju Kumar,raju.kumar.work@examplemail.com,9876543210,Acme Technologies,Software Engineer
```

### `sample_data/sample_resume.pdf` (text content)

```
Raju Kumar
AI/ML Engineer & Backend Developer (Spring Boot)
Hyderabad, Telangana, India
Email: raju.kumar@example.com | Phone: +91 98765 12345

SUMMARY
Graduating Computer Science Engineering (AI & ML) student with hands-on experience...

SKILLS
Python, Java, Spring Boot, Machine Learning, Natural Language Processing, SQL, PostgreSQL, AWS, Docker, Git, REST APIs

EXPERIENCE
Software Engineering Intern - Acme Technologies
Jan 2025 - Present
- Built and shipped backend microservices using Spring Boot and PostgreSQL.

Machine Learning Intern - DataWorks Labs
Jun 2024 - Dec 2024
- Trained and deployed NLP classification models for support-ticket triage.

EDUCATION
Bachelor of Technology in Computer Science Engineering (AI & ML)
Vardhaman College of Engineering
2022 - 2026
```

---

## Example Output

### Projected output (`output/result.json`)

```json
{
  "candidate_id": "cand_c21de392a2d8aed6",
  "full_name": "Raju Kumar",
  "primary_email": "raju.kumar.work@examplemail.com",
  "phone": "+919876543210",
  "headline": "AI/ML Engineer & Backend Developer (Spring Boot)",
  "location": {
    "city": "Hyderabad",
    "region": "Telangana",
    "country": "India"
  },
  "skills": [
    "Python", "Java", "Spring Boot", "Machine Learning",
    "Natural Language Processing", "SQL", "PostgreSQL",
    "AWS", "Docker", "Git", "REST APIs"
  ],
  "years_experience": 1.9,
  "education": [
    {
      "institution": "Vardhaman College of Engineering",
      "degree": "Bachelor of Technology in Computer Science Engineering (AI & ML)",
      "field_of_study": null,
      "start_date": "2022-01",
      "end_date": "2026-01",
      "source": "resume_pdf"
    }
  ],
  "overall_confidence": 0.8708
}
```

### Canonical profile (`CandidateProfile`) — before projection

The full canonical document (including `provenance[]`, all `emails[]`, all `phones[]`, per-skill `confidence` and `sources`, and full `experience[]` entries) is validated internally before being passed to the projection layer. Run with `--verbose` to see the pre-projection canonical score logged.

---

## Design Decisions

### Why Pydantic v2 models?

Pydantic gives declarative field validation, free JSON serialization, and a single schema definition that serves as the contract between every pipeline stage. The alternative (plain `dataclasses` + manual serialization) requires substantially more boilerplate for marginal performance gain irrelevant at this scale.

### Why `phonenumbers` (libphonenumber)?

Phone number formats vary across 200+ countries. A hand-written regex reliably handles one or two formats and silently corrupts the rest. `phonenumbers` is the same library used by Google, WhatsApp, and Twilio in production — it is the only correct choice for international phone normalization.

### Why `pdfplumber` for PDF extraction?

`pdfplumber` is a clean wrapper around `pdfminer.six` with better text-ordering and table-detection. PyMuPDF (fitz) is faster but GPL-licensed (enterprise licensing concern). The heuristic section-detection approach is explicitly designed so the extractor class can be swapped for an ML-based parser (LayoutLM, etc.) without changing any other pipeline stage.

### Why two separate schema validation passes?

A pre-projection canonical validation catches extraction/merge bugs early with rich context. A post-projection validation enforces the caller's contract (required fields). A single pass would only catch one class of error and miss the other.

---

## Merge Strategy

| Field | Rule | Winner on conflict |
|-------|------|--------------------|
| `full_name` | Longest valid name | Whichever source provides it |
| `emails` | Union, deduplicated (lowercase key) | Both |
| `phones` | Union, deduplicated (E.164 key) | Both |
| `headline` | Priority: resume wins | Resume PDF |
| `location` | Priority: resume wins | Resume PDF |
| `skills` | Union, deduplicated (canonical lowercase key) | Both |
| `experience` | Merge + dedup by (company, title, start_date) | Resume PDF first |
| `education` | Merge + dedup by (institution, degree) | Resume PDF first |

All decisions are **deterministic** — same inputs always produce the same output.

---

## Confidence Scoring

Baseline scores per source:

| Source | Baseline |
|--------|----------|
| Resume PDF | 0.90 |
| Recruiter CSV | 0.80 |

Adjustments:

| Condition | Adjustment |
|-----------|-----------|
| Cross-source agreement | +0.10 |
| Cross-source conflict | −0.15 |
| Missing field | 0.0 |

`overall_confidence` is a **weighted average** across fields, with identity-critical fields (name, email, skills) weighted highest.

---

## Projection Layer

The projection config (`config/projection.json`) drives the output shape at runtime:

```json
{
  "fields": [
    { "path": "candidate_id", "required": true },
    { "path": "primary_email", "from": "emails[0]" },
    { "path": "phone", "from": "phones[0]", "normalize": "E164" },
    { "path": "skills", "from": "skills[].name", "normalize": "canonical" }
  ],
  "include_confidence": true,
  "on_missing": "null"
}
```

**Supported features:**

| Feature | Config key | Example |
|---------|-----------|---------|
| Field selection | `path` | `"path": "full_name"` |
| Field renaming | `path` ≠ canonical key | `"path": "candidate_name"` |
| Path remapping | `from` | `"from": "emails[0]"` |
| List-map syntax | `from` with `[]` | `"from": "skills[].name"` |
| Normalizer | `normalize` | `"normalize": "E164"` or `"canonical"` |
| Required field | `required` | `"required": true` |
| Missing strategy | `on_missing` | `"null"` \| `"omit"` \| `"error"` |
| Confidence toggle | `include_confidence` | `true` \| `false` |

---

## Schema Validation

Two schemas are validated:

1. **Internal canonical schema** (`CANONICAL_SCHEMA` in `schema_validator.py`) — always validated before projection.
2. **Projected output schema** — dynamically built from the projection config; enforces `required` fields.

Both use `jsonschema` Draft 7. All errors are collected and returned as a list (not just the first one).

---

## Provenance Tracking

Every field in the canonical profile has an entry in `provenance[]`:

```json
{
  "field": "headline",
  "source": "resume_pdf",
  "method": "merge_priority",
  "value_summary": "AI/ML Engineer & Backend Developer (Spring Boot)"
}
```

Methods: `direct_extraction`, `regex_match`, `heuristic`, `default`, `merge_union`, `merge_priority`.

---

## Edge Cases

| Edge Case | Behaviour |
|-----------|-----------|
| Missing CSV file | Warning logged; pipeline continues with PDF only |
| Missing PDF file | Warning logged; pipeline continues with CSV only |
| Both sources missing | Exit code 1, clean error message |
| Empty PDF (0 bytes) | Warning; empty result; pipeline continues |
| Corrupted PDF | Exception caught; warning; empty result; no crash |
| Corrupted CSV row | Row skipped; warning; pipeline continues |
| Invalid phone number | Dropped; warning logged; not fatal |
| Duplicate skills | Deduplicated by canonical lowercase key |
| Conflicting names | Longest name wins; conflict penalized in confidence |
| Missing required projection field | `ProjectionError`; exit code 1 |
| Invalid projection path | Treated as missing; controlled by `on_missing` strategy |
| Malformed config JSON | `ProjectionError`; exit code 1; clean message |
| Empty inputs (no fields extracted) | Valid empty `CandidateProfile`; `overall_confidence: 0.0` |

---

## Assumptions

1. **Default phone region: India (`IN`).** Configurable via `RecordNormalizer(default_phone_region="XX")`.
2. **One candidate per pipeline run.** CSV extractor reads the first valid row.
3. **Resume PDF uses standard English section headings** (SKILLS, EXPERIENCE, EDUCATION, SUMMARY).
4. **Skills column not expected in recruiter CSV** (per assignment schema).

---

## Tradeoffs

| Area | Decision | Tradeoff |
|------|----------|----------|
| Resume parsing | Heuristic section splitter | High coverage on standard resumes; lower recall on non-standard layouts |
| Projection schema | Top-level required fields only | Simpler validation; does not enforce deep nested required keys |
| `candidate_id` | Hash of emails + phones | Deterministic but changes if identifying fields change between runs |
| Date precision | `YYYY-MM` only | Sufficient for all downstream uses; day-level precision unavailable from free text |

---

## Testing

```bash
# Run all tests
python3 -m pytest tests/ -v

# Run with coverage
python3 -m pytest tests/ --cov=src --cov=app --cov-report=term-missing

# Run a specific test file
python3 -m pytest tests/test_phone_normalization.py -v

# Run a specific edge-case group
python3 -m pytest tests/test_pipeline_e2e.py -v -k "edge"
```

**Test categories:**

| File | Tests | Type |
|------|-------|------|
| `test_phone_normalization.py` | 9 | Unit |
| `test_skill_normalization.py` | 10 | Unit |
| `test_merge_policy.py` | 12 | Unit + Integration |
| `test_confidence_scoring.py` | 8 | Unit |
| `test_projection.py` | 19 | Unit |
| `test_schema_validation.py` | 7 | Unit |
| `test_extractors.py` | 14 | Unit + Integration |
| `test_pipeline_e2e.py` | 23 | Integration + E2E + Edge Cases |
| **Total** | **103** | |

---

## Coverage Report

```
Name                                   Stmts   Miss  Cover
----------------------------------------------------------
app.py                                   108     22    80%
src/confidence/confidence_engine.py       76      6    92%
src/extractors/csv_extractor.py           86     14    84%
src/extractors/pdf_extractor.py          253     36    86%
src/merger/conflict_resolver.py           41      0   100%
src/merger/profile_merger.py             122      2    98%
src/models/candidate.py                   85      0   100%
src/normalizers/date_normalizer.py        22      3    86%
src/normalizers/phone_normalizer.py       29      0   100%
src/normalizers/record_normalizer.py      29      0   100%
src/normalizers/skill_normalizer.py       20      0   100%
src/projection/projection_engine.py       83      7    92%
src/provenance/provenance_tracker.py      10      0   100%
src/validation/schema_validator.py        27      0   100%
src/utils/helpers.py                      58     11    81%
----------------------------------------------------------
TOTAL                                   1049    101    90%
```

---

## Assignment Requirement Coverage

| Requirement | Status | File |
|-------------|--------|------|
| Structured source (CSV) | ✅ PASS | `csv_extractor.py` |
| Unstructured source (PDF) | ✅ PASS | `pdf_extractor.py` |
| Canonical schema | ✅ PASS | `candidate.py` |
| Phone normalization (E.164) | ✅ PASS | `phone_normalizer.py` |
| Skill canonicalization | ✅ PASS | `skill_normalizer.py` |
| Date normalization (YYYY-MM) | ✅ PASS | `date_normalizer.py` |
| Conflict resolution | ✅ PASS | `conflict_resolver.py` |
| Deduplication (email, phone, skill, exp, edu) | ✅ PASS | `profile_merger.py` |
| Provenance tracking | ✅ PASS | `provenance_tracker.py` |
| Confidence scoring (per-field + overall) | ✅ PASS | `confidence_engine.py` |
| Runtime projection config | ✅ PASS | `projection_engine.py` |
| Field selection | ✅ PASS | `projection_engine.py` |
| Field renaming | ✅ PASS | `projection_engine.py` |
| Path remapping (dotted + list index + map) | ✅ PASS | `projection_engine.py` |
| Missing value strategies (null/omit/error) | ✅ PASS | `projection_engine.py` |
| Per-field required override | ✅ PASS | `projection_engine.py` |
| Normalizer in projection (E164, canonical) | ✅ PASS | `projection_engine.py` |
| Confidence toggle | ✅ PASS | `projection_engine.py` |
| Schema validation — canonical | ✅ PASS | `schema_validator.py` |
| Schema validation — projected output | ✅ PASS | `schema_validator.py` |
| CLI interface (all 4 flags) | ✅ PASS | `app.py` |
| CLI checkpoints (6 print lines) | ✅ PASS | `app.py` |
| Graceful error handling (never crash) | ✅ PASS | All modules |
| SOLID principles + type hints | ✅ PASS | All `src/` modules |
| Pydantic/dataclass models | ✅ PASS | `candidate.py` |
| Separate modules per stage | ✅ PASS | `src/` directory |
| Unit tests | ✅ PASS | `tests/test_phone_normalization.py` etc. |
| Integration tests | ✅ PASS | `tests/test_merge_policy.py`, `test_extractors.py` |
| End-to-end pipeline test | ✅ PASS | `tests/test_pipeline_e2e.py` |
| Edge case: missing CSV | ✅ PASS | `test_pipeline_e2e.py` |
| Edge case: missing PDF | ✅ PASS | `test_pipeline_e2e.py` |
| Edge case: empty PDF | ✅ PASS | `test_pipeline_e2e.py` |
| Edge case: corrupted PDF | ✅ PASS | `test_pipeline_e2e.py` |
| Edge case: invalid phone | ✅ PASS | `test_pipeline_e2e.py` |
| Edge case: duplicate skills | ✅ PASS | `test_pipeline_e2e.py` |
| Edge case: conflicting names | ✅ PASS | `test_pipeline_e2e.py` |
| Edge case: missing required config field | ✅ PASS | `test_pipeline_e2e.py` |
| Edge case: invalid projection path | ✅ PASS | `test_pipeline_e2e.py` |
| Edge case: malformed JSON | ✅ PASS | `test_pipeline_e2e.py` |
| Sample input files | ✅ PASS | `sample_data/` |
| Projection config example | ✅ PASS | `config/projection.json` |
| README | ✅ PASS | `README.md` |
| Technical design document | ✅ PASS | `docs/technical_design.md` |
| 80%+ test coverage | ✅ PASS | 90% total |
| PEP 8 compliant | ✅ PASS | All files |
| No TODOs / placeholders | ✅ PASS | All files |

**All assignment requirements have been implemented and validated through automated tests..**

---

## Future Improvements

1. **ML-based resume parser** (LayoutLM / Donut) for higher extraction recall on non-standard layouts.
2. **Batch processing mode** with `ProcessPoolExecutor` for thousands of candidates.
3. **Async PDF extraction** — process CSV and PDF sources concurrently.
4. **Plugin architecture** for extractors — formal `BaseExtractor` ABC + registry for new source types.
5. **Dynamic skill taxonomy** backed by a database or API (O*NET, ESCO).
6. **Confidence calibration** against a labeled candidate dataset.
7. **Structured logging** (structlog) + metrics (Prometheus) for production observability.
8. **Stable entity resolution** via a UUID store (database) instead of per-run hash-based IDs.
