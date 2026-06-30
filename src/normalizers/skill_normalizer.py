"""Skill normalization and canonicalization.

Free-text skill tokens extracted from a resume or supplied by a recruiter
arrive in wildly inconsistent forms ("py", "Python3", "PYTHON"). This
module maps every known alias to one canonical display form and
deduplicates case-insensitively.

Design decision: unknown skills.
---------------------------------
A skill that is not present in the canonical mapping is **not** dropped.
Title-casing every unrecognized token is a poor default. Instead we
preserve the original casing for unknown skills but still deduplicate
them case-insensitively, on the assumption that the source text already
capitalizes proper nouns / acronyms reasonably (e.g. "Kubernetes",
"GraphQL"). The canonical map is intentionally small and is meant to be
extended over time (e.g. backed by a real taxonomy service in
production) -- see the design document's "Future Improvements" section.
"""

from __future__ import annotations

from typing import Iterable, List

# Canonical alias map. Keys are lowercased lookup forms; values are the
# single canonical display form to emit.
CANONICAL_SKILL_MAP: dict = {
    "python": "Python",
    "python3": "Python",
    "py": "Python",
    "spring boot": "Spring Boot",
    "springboot": "Spring Boot",
    "spring-boot": "Spring Boot",
    "js": "JavaScript",
    "javascript": "JavaScript",
    "java script": "JavaScript",
    "ts": "TypeScript",
    "typescript": "TypeScript",
    "java": "Java",
    "j2ee": "Java",
    "reactjs": "React",
    "react.js": "React",
    "react": "React",
    "nodejs": "Node.js",
    "node.js": "Node.js",
    "node": "Node.js",
    "ml": "Machine Learning",
    "machine learning": "Machine Learning",
    "ai": "Artificial Intelligence",
    "artificial intelligence": "Artificial Intelligence",
    "nlp": "Natural Language Processing",
    "natural language processing": "Natural Language Processing",
    "sql": "SQL",
    "mysql": "MySQL",
    "postgres": "PostgreSQL",
    "postgresql": "PostgreSQL",
    "aws": "AWS",
    "amazon web services": "AWS",
    "gcp": "Google Cloud Platform",
    "google cloud": "Google Cloud Platform",
    "google cloud platform": "Google Cloud Platform",
    "docker": "Docker",
    "k8s": "Kubernetes",
    "kubernetes": "Kubernetes",
    "git": "Git",
    "github": "GitHub",
    "rest": "REST APIs",
    "rest api": "REST APIs",
    "rest apis": "REST APIs",
    "restful api": "REST APIs",
    "django": "Django",
    "flask": "Flask",
    "fastapi": "FastAPI",
    "fast api": "FastAPI",
    "c++": "C++",
    "cpp": "C++",
    "c#": "C#",
    "csharp": "C#",
    "html": "HTML",
    "css": "CSS",
    "html5": "HTML",
    "css3": "CSS",
}


def normalize_skill(raw_skill: str) -> str:
    """Normalize a single skill token to its canonical display form."""

    key = raw_skill.strip().lower()
    if key in CANONICAL_SKILL_MAP:
        return CANONICAL_SKILL_MAP[key]
    return raw_skill.strip()


def normalize_skills(raw_skills: Iterable[str]) -> List[str]:
    """Normalize, deduplicate (case-insensitively) and sort-stabilize a
    collection of raw skill tokens.

    Deduplication is keyed on the *normalized lowercase* form so that
    "Python" and "python3" collapse to a single "Python" entry, while
    preserving the order in which each canonical skill was first seen.
    """

    seen: set = set()
    result: List[str] = []
    for raw in raw_skills:
        if not raw or not raw.strip():
            continue
        normalized = normalize_skill(raw)
        dedup_key = normalized.lower()
        if dedup_key not in seen:
            seen.add(dedup_key)
            result.append(normalized)
    return result
