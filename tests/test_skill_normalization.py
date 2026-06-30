"""Unit tests for the skill normalizer."""

from src.normalizers.skill_normalizer import normalize_skill, normalize_skills


class TestNormalizeSkill:
    def test_known_alias_lowercase(self) -> None:
        assert normalize_skill("python") == "Python"

    def test_known_alias_mixed_case(self) -> None:
        assert normalize_skill("PyThOn3") == "Python"

    def test_short_alias(self) -> None:
        assert normalize_skill("py") == "Python"

    def test_spring_boot_variants(self) -> None:
        assert normalize_skill("spring boot") == "Spring Boot"
        assert normalize_skill("springboot") == "Spring Boot"
        assert normalize_skill("SpringBoot".lower()) == "Spring Boot"

    def test_javascript_variants(self) -> None:
        assert normalize_skill("js") == "JavaScript"
        assert normalize_skill("JavaScript") == "JavaScript"

    def test_unknown_skill_preserves_original_casing(self) -> None:
        assert normalize_skill("Kubernetes Operators") == "Kubernetes Operators"

    def test_whitespace_is_stripped(self) -> None:
        assert normalize_skill("  python  ") == "Python"


class TestNormalizeSkills:
    def test_deduplicates_case_insensitively(self) -> None:
        result = normalize_skills(["Python", "python3", "PY", "Java"])
        assert result == ["Python", "Java"]

    def test_drops_empty_entries(self) -> None:
        result = normalize_skills(["Python", "", "   ", "Java"])
        assert result == ["Python", "Java"]

    def test_empty_list_returns_empty_list(self) -> None:
        assert normalize_skills([]) == []

    def test_preserves_first_seen_order(self) -> None:
        result = normalize_skills(["SQL", "Python", "sql"])
        assert result == ["SQL", "Python"]

    def test_duplicate_skills_across_many_aliases(self) -> None:
        result = normalize_skills(["js", "JavaScript", "javascript", "JS"])
        assert result == ["JavaScript"]
