# Multi-Source Candidate Data Transformer — Technical Design Document

**Author:** Candidate submission  
**Assignment:** Eightfold Engineering Intern — Multi-Source Candidate Data Transformer  
**Date:** 2026

---

## 1. Problem Statement

Candidate data arrives from multiple, structurally different sources (recruiter CSVs, resume PDFs, LinkedIn exports, ATS exports, etc.). Each source has its own schema, encoding conventions, and quality characteristics. The system must ingest data from at least one structured and one unstructured source, normalize it to a single canonical schema, merge records with explicit conflict resolution, produce explainable confidence scores, and emit a configurable projected output — all without ever crashing, even on severely malformed inputs.

---

## 2. System Architecture

```
┌──────────────────────────────────────────────────────────────────────┐
│                         CLI / Orchestrator (app.py)                  │
└──────────────────────┬───────────────────────────────────────────────┘
                       │
          ┌────────────▼────────────┐
          │    DETECTION LAYER      │  Identifies source type by file
          │  (implicit via args)    │  extension / argument flag
          └────────────┬────────────┘
                       │
     ┌─────────────────┴──────────────────┐
     │                                    │
┌────▼─────────┐                 ┌────────▼──────────┐
│ CSV Extractor│                 │ PDF Extractor      │
│ (structured) │                 │ (unstructured)     │
│              │                 │ pdfplumber +       │
│ csv.DictReader│                │ heuristic section  │
│ header alias │                 │ detection          │
│ resolution   │                 │                    │
└────┬─────────┘                 └────────┬───────────┘
     │ RawCandidate                       │ RawCandidate
     └─────────────────┬──────────────────┘
                       │
          ┌────────────▼────────────┐
          │  NORMALIZATION LAYER    │  phone → E.164
          │  (RecordNormalizer)     │  skills → canonical map
          └────────────┬────────────┘  dates  → YYYY-MM
                       │
          ┌────────────▼────────────┐
          │     MERGE LAYER         │  Deterministic field-level merge
          │  (ProfileMerger)        │  Resume PDF > Recruiter CSV
          │  + ConflictResolver     │  Union for lists, priority for scalars
          └────────────┬────────────┘
                       │  CandidateProfile + MergeReport
          ┌────────────▼────────────┐
          │  CONFIDENCE ENGINE      │  Per-field & per-skill scoring
          │                         │  Agreement bonus / conflict penalty
          └────────────┬────────────┘
                       │
          ┌────────────▼────────────┐
          │  PROJECTION LAYER       │  Field selection / renaming / remapping
          │  (ProjectionEngine)     │  Configurable missing-value strategy
          └────────────┬────────────┘
                       │
          ┌────────────▼────────────┐
          │  SCHEMA VALIDATION      │  jsonschema Draft 7
          │  (SchemaValidator)      │  Canonical + projected output
          └────────────┬────────────┘
                       │
                  output/result.json
```

---

## 3. Data Flow

```
recruiter.csv ──► CSVExtractor  ──► RawCandidate(source=recruiter_csv)
                                              │
                                    RecordNormalizer
                                              │
                                    normalized_csv_record
                                              │
                                              ├──────────────────────────────┐
                                              │                              │
sample_resume.pdf ──► PDFExtractor ──► RawCandidate(source=resume_pdf)      │
                                              │                              │
                                    RecordNormalizer                         │
                                              │                              │
                                    normalized_pdf_record ◄─────────────────┘
                                              │
                                    ProfileMerger.merge()
                                              │
                               CandidateProfile + MergeReport
                                              │
                                    ConfidenceEngine.score()
                                              │
                                    CandidateProfile (scored)
                                              │
                                    SchemaValidator.validate_canonical()
                                              │
                                    ProjectionEngine.project(config)
                                              │
                                    projected_dict
                                              │
                                    SchemaValidator.validate_projection()
                                              │
                                    output/result.json
```

---

## 4. Canonical Schema

The canonical schema is implemented as Pydantic v2 models in `src/models/candidate.py`. Key design points:

| Field            | Type              | Notes                                         |
|------------------|-------------------|-----------------------------------------------|
| `candidate_id`   | `str`             | SHA-256 hash of union of emails+phones; deterministic |
| `full_name`      | `str`             | Merge policy: longest valid name wins         |
| `emails`         | `List[str]`       | Union-deduplicated, lowercased                |
| `phones`         | `List[str]`       | Union-deduplicated, E.164-normalized          |
| `location`       | `Location`        | Resume wins; city/region/country              |
| `links`          | `Links`           | LinkedIn, GitHub, portfolio, other            |
| `headline`       | `str`             | Resume wins                                   |
| `years_experience` | `float`         | Derived from normalized experience dates      |
| `skills`         | `List[Skill]`     | Per-skill confidence + source attribution     |
| `experience`     | `List[ExperienceEntry]` | Deduped by (company, title, start_date)  |
| `education`      | `List[EducationEntry]` | Deduped by (institution, degree)         |
| `provenance`     | `List[ProvenanceEntry]` | Full field-level audit trail            |
| `overall_confidence` | `float`       | Weighted average of field confidence scores   |

---

## 5. Merge Strategy

Priority rule: **Resume PDF > Recruiter CSV** for all scalar conflicts.

| Field        | Strategy                             | Reason                                               |
|--------------|--------------------------------------|------------------------------------------------------|
| `full_name`  | Longest valid name wins              | Recruiter CSVs often truncate; resume is authoritative |
| `emails`     | Union + deduplicate (lowercase key)  | Both sources may have unique contact points          |
| `phones`     | Union + deduplicate (E.164 key)      | Same as emails                                       |
| `headline`   | Resume wins                          | Candidate-authored; more accurate than recruiter label |
| `location`   | Resume wins                          | Candidate-reported; recruiter may have stale data    |
| `skills`     | Union + deduplicate (canonical key)  | Both sources add information; no single source is complete |
| `experience` | Resume wins; dedup by (company, title, start) | Resume entries are richer; CSV adds current role |
| `education`  | Merge + dedup by (institution, degree) | Education rarely conflicts between sources          |

All decisions are **deterministic**: given the same two inputs, the same output is always produced.

---

## 6. Conflict Resolution Strategy

Conflicts are surfaced explicitly via `MergeReport.field_status` (a `MergeFieldStatus` enum: `AGREEMENT`, `CONFLICT`, `SINGLE_SOURCE`, `MISSING`) rather than being silently overwritten. This serves two purposes:

1. The Confidence Engine can apply different scoring adjustments per status (agreement bonus, conflict penalty).
2. The audit trail (provenance log) records *which source won and why*, so a human reviewer can trace any field value back to its origin.

---

## 7. Provenance Strategy

Every field value in the canonical profile has a corresponding `ProvenanceEntry`:

```json
{
  "field": "headline",
  "source": "resume_pdf",
  "method": "merge_priority",
  "value_summary": "AI/ML Engineer & Backend Developer (Spring Boot)"
}
```

Provenance is recorded by `ProvenanceTracker` (called from the merge layer, which is the only place that knows how each field value was determined). The design keeps provenance recording as a single, testable concern rather than scattering `.append(...)` calls across extractors, normalizers, and the merger.

---

## 8. Confidence Scoring Strategy

| Condition                        | Score adjustment                          |
|----------------------------------|-------------------------------------------|
| Resume PDF (baseline)            | 0.90                                      |
| Recruiter CSV (baseline)         | 0.80                                      |
| Cross-source agreement           | + 0.10 bonus on top of highest baseline   |
| Cross-source conflict            | − 0.15 penalty on winning source baseline |
| Missing field                    | 0.0 (no evidence)                         |

**Field weights** for `overall_confidence` weighted average:

| Field             | Weight |
|-------------------|--------|
| `full_name`       | 1.0    |
| `emails`          | 1.0    |
| `phones`          | 0.8    |
| `skills`          | 1.0    |
| `experience`      | 0.7    |
| `headline`        | 0.6    |
| `education`       | 0.5    |
| `location`        | 0.5    |
| `years_experience`| 0.4    |

Identity-critical fields (name, email, skills) dominate the overall score, ensuring a profile with rich contact data but no location still scores above a profile with a location but no identifying fields.

---

## 9. Projection Strategy

The projection layer is a runtime configuration-driven transformation that:

1. **Field selection** — only configured fields appear in the output.
2. **Field renaming** — `"path"` is the output key; it does not need to match the canonical field.
3. **Path remapping** — `"from"` is a dotted/indexed path into the canonical document. Supports `a.b`, `a[0]`, and `a[].b` (list-map) syntax.
4. **Normalizer application** — `"normalize": "E164"` or `"canonical"` post-processes the extracted value.
5. **Missing-value strategy** — document-wide `on_missing: "null" | "omit" | "error"` with per-field `required: true` override.
6. **Confidence toggle** — `include_confidence: true` appends `overall_confidence` to the output.

**Why not a fixed projection?** Different downstream consumers (ATS, CRM, search index, API response) need different shapes. A fixed canonical output would force every consumer to re-transform it. A configurable projection pushes the responsibility to configuration rather than code.

---

## 10. Schema Validation Strategy

Two validation passes occur:

1. **Canonical schema validation** (before projection) — verifies the internal `CandidateProfile` conforms to the assignment's required output shape. This catches bugs in the extraction/merge layers.
2. **Projected output validation** (after projection) — enforces that required fields (as declared in the projection config) actually appear in the final document.

Both use `jsonschema` Draft 7. Validation errors are collected in full (not just the first error) and returned as a list of human-readable messages.

---

## 11. Design Decisions — Reviewer Q&A

### Why Pydantic v2, not plain dataclasses?
Pydantic gives free JSON (de)serialization, field-level validation, and a single schema definition point. Plain dataclasses require manual `__post_init__` validation and a separate JSON serializer. The tradeoff is a heavier dependency; given that `jsonschema` is already required, the marginal cost is low.

**Alternative:** Python `dataclasses` with `marshmallow` for serialization. Less magic, but more boilerplate for a marginal performance gain irrelevant at this scale.

### Why `phonenumbers` (libphonenumber) and not regex?
Phone number formats have 200+ country variants. Hand-written regex reliably handles one or two and silently corrupts the rest. `phonenumbers` is the same library used by Google, WhatsApp, and Twilio in production.

**Alternative:** A regex. Simpler dependency tree, but incorrect for international numbers.

### Why pdfplumber and not pdfminer directly or PyMuPDF?
`pdfplumber` is a high-level wrapper around pdfminer.six with a cleaner API and better table-detection. PyMuPDF (fitz) is faster but GPL-licensed, which is a licensing concern in enterprise software. The tradeoff is slightly more startup overhead from pdfminer; irrelevant for a pipeline processing individual records.

### Why a heuristic section-splitter and not a trained NLP model?
A production resume parser would use a fine-tuned LayoutLM or similar model. For an intern assignment scope, a heuristic section-splitter demonstrates understanding of the parsing problem without introducing ML infrastructure. The architecture explicitly separates the `PDFExtractor` from the rest of the pipeline so swapping in an ML extractor later requires only changing that class.

### Why two separate schema validation passes (canonical + projected)?
A single post-projection validation only catches problems in the final document. A pre-projection canonical validation catches bugs in the extraction/merge/confidence layers earlier and with richer error context. The cost is two `Draft7Validator` calls; the benefit is faster, more localized debugging.

### How does this scale to thousands of candidates?

| Concern | Current design | Production path |
|---------|---------------|-----------------|
| Throughput | Single-process, sequential | Add a `BatchPipeline` wrapper that uses `concurrent.futures.ProcessPoolExecutor` to parallelize across CPU cores |
| PDF extraction | Synchronous pdfplumber | Async extraction with `asyncio` + thread pool; or offload to a dedicated extraction worker |
| Canonical map | In-memory dict | Back `CANONICAL_SKILL_MAP` with a Redis or Postgres lookup for dynamic taxonomy updates without redeployment |
| Output storage | Local file | Replace `Path.write_text()` with S3 / GCS client call |
| Schema version | Hardcoded | Version the canonical schema; validate against a versioned registry |
| Observability | `logging` module | Replace with structured JSON logs (structlog) + metrics emission (Prometheus) |

---

## 12. Edge Cases Handled

| Edge Case | Handling |
|-----------|---------|
| Missing CSV file | Warning logged; extraction returns empty `RawCandidate`; pipeline continues with PDF only |
| Missing PDF file | Warning logged; extraction returns empty `RawCandidate`; pipeline continues with CSV only |
| Empty PDF (zero bytes) | pdfplumber raises on open; caught; warning recorded; empty result |
| Corrupted PDF | pdfplumber exception caught; warning recorded; empty result; never crashes |
| Corrupted CSV row | `csv.Error` or per-row exception caught; row skipped; pipeline continues |
| Invalid phone number | `phonenumbers.NumberParseException` caught; number dropped from output; warning logged |
| Duplicate skills across sources | Canonical-key deduplication in both normalizer and merger |
| Conflicting names | `resolve_name` returns longest; status recorded as `CONFLICT`; confidence penalized |
| Empty inputs (both sources) | Valid empty `CandidateProfile` produced; schema validates (all required fields have defaults) |
| Missing projection field | Controlled by `on_missing` strategy: `null`, `omit`, or `error` |
| Required field missing | `ProjectionError` raised; caught in CLI; exit code 1; no output written |
| Invalid projection path | `get_by_path` returns `None`; handled as missing value per strategy |
| Malformed config JSON | `json.JSONDecodeError` wrapped in `ProjectionError`; clean error message |
| Invalid `on_missing` value | `ProjectionError` raised before any field processing |
| Invalid `normalize` value | `ProjectionError` raised; field not processed |
| Both sources missing | CLI returns exit code 1 with clean message; no crash |

---

## 13. Assumptions

1. **Default phone region is India (`IN`).** Bare national numbers (e.g. `9876543210`) are ambiguous. The recruiter and candidate are assumed to be in India per the assignment's example data. This is configurable via `RecordNormalizer(default_phone_region="US")`.
2. **One candidate per pipeline run.** The CSV extractor reads the first valid row. Batch processing (many candidates per CSV) is architecturally supported but not wired into the CLI.
3. **Resume PDF uses standard section headings.** The section splitter recognizes common English headers. Non-standard or multilingual resumes will extract fewer fields but never crash.
4. **Skills in CSV are not expected.** The assignment's CSV schema has no skills column. If a CSV variant includes one, adding a `skills` alias to `_HEADER_ALIASES` is sufficient.

---

## 14. Known Tradeoffs

| Tradeoff | Decision | Reason |
|----------|---------- |--------|
| Resume parsing accuracy vs. complexity | Heuristic section splitter | ML-based parsers require labeled training data and model infrastructure; out of scope for intern assignment |
| Projection schema strictness | Only top-level required fields enforced | Full deep-nested projected schema would require replicating the projection engine's path semantics in JSON Schema; not justified by assignment requirements |
| `candidate_id` stability | Hash of emails + phones | Adding/removing a source email changes the ID; in production, a stable entity resolution store (e.g. a UUID assigned at first-ingest and stored in a DB) would be more robust |
| Date normalization precision | `YYYY-MM` only | Day-level precision is rarely available in free-text resume dates; `YYYY-MM` is sufficient for `years_experience` computation and deduplication |

---

## 15. Future Improvements

1. **ML-based resume section parser** (LayoutLM, Donut, or fine-tuned BERT) for significantly higher extraction recall on non-standard resume layouts.
2. **Skill taxonomy service** — replace the in-process dict with an API-backed taxonomy (O*NET, ESCO, custom) for broader coverage and centralized updates.
3. **Batch processing mode** — `BatchPipeline` + `ProcessPoolExecutor` to process thousands of (csv_row, pdf_path) pairs concurrently.
4. **Async extraction** — extract CSV and PDF in parallel (currently sequential) for ~50% latency reduction on I/O-bound PDF reads.
5. **Plugin architecture for extractors** — a formal `BaseExtractor` ABC with a registry, so new source types (LinkedIn JSON export, ATS API response) can be added without modifying the core pipeline.
6. **Provenance storage** — emit the provenance log to a structured log sink or data warehouse for offline auditing of extraction quality across thousands of candidates.
7. **Confidence model calibration** — the baseline weights (0.90, 0.80) and adjustment values (+0.10, −0.15) are domain assumptions; calibrating them against a labeled dataset would make the scores statistically meaningful.
